#!/usr/bin/env python3
import argparse
import os
import re
import sys
from functools import lru_cache

import requests
from guessit import guessit

sys.stdout.reconfigure(line_buffering=True)

VIDEO_EXTS = {".mkv", ".mp4", ".avi", ".mov", ".wmv", ".m4v", ".flv", ".ts"}
TMDB_BASE = "https://api.themoviedb.org/3"

INVALID_CHARS = r'[\\/:*?"<>|]'

EP_PATTERNS = [
    re.compile(r"[sS](\d{1,2})[eE](\d{1,3})"),
    re.compile(r"(\d{1,2})x(\d{1,3})"),
]

EP_ONLY_PATTERNS = [
    re.compile(r"\bep\.?\s*(\d{1,3})\b", re.IGNORECASE),
    re.compile(r"\bepisode\s*(\d{1,3})\b", re.IGNORECASE),
]

SEASON_DIR_RE = re.compile(r"^(season[\s_.-]*\d+|s\d{1,2}|specials)$", re.IGNORECASE)

_SEASON_NUM_RE = re.compile(r"^season[\s_.-]*(\d+)$", re.IGNORECASE)
_S_NUM_RE = re.compile(r"^s(\d{1,2})$", re.IGNORECASE)

SEASON_REPORT = []

EPISODE_OFFSET = 0


def sanitize(name: str) -> str:
    name = re.sub(INVALID_CHARS, "", name)
    return name.strip()


def _normalize_title(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", s.strip().lower()).strip()


def _pick_best(results: list, query: str, name_keys: tuple, year: str | None = None):
    if not results:
        return None
    norm = _normalize_title(query)
    exact = [r for r in results if any(_normalize_title(r.get(key) or "") == norm for key in name_keys)]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1 and year:
        for r in exact:
            release_year = (r.get("release_date") or r.get("first_air_date") or "")[:4]
            if release_year == year:
                return r
    if exact:
        return exact[0]
    return results[0]


class Tmdb:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.session = requests.Session()

    def _get(self, path: str, **params):
        params["api_key"] = self.api_key
        r = self.session.get(f"{TMDB_BASE}{path}", params=params, timeout=15)
        r.raise_for_status()
        return r.json()

    @lru_cache(maxsize=512)
    def search_movie(self, title: str, year: str | None):
        params = {"query": title}
        if year:
            params["year"] = year
        data = self._get("/search/movie", **params)
        results = data.get("results") or []
        if not results and year:
            data = self._get("/search/movie", query=title)
            results = data.get("results") or []
        return _pick_best(results, title, ("title", "original_title"), year)

    @lru_cache(maxsize=256)
    def search_tv(self, name: str):
        data = self._get("/search/tv", query=name)
        results = data.get("results") or []
        return _pick_best(results, name, ("name", "original_name"))

    @lru_cache(maxsize=256)
    def get_season(self, tv_id: int, season_number: int):
        return self._get(f"/tv/{tv_id}/season/{season_number}")

    @lru_cache(maxsize=256)
    def get_tv_details(self, tv_id: int):
        return self._get(f"/tv/{tv_id}")

    def match_season_by_name(self, tv_id: int, name_suffix: str):
        norm_suffix = _normalize_title(name_suffix)
        if not norm_suffix:
            return None
        try:
            details = self.get_tv_details(tv_id)
        except requests.HTTPError:
            return None
        for s in details.get("seasons", []):
            if norm_suffix in _normalize_title(s.get("name") or ""):
                return s["season_number"]
        return None


def season_from_dirname(dirname: str):
    m = _SEASON_NUM_RE.match(dirname)
    if m:
        return int(m.group(1))
    m = _S_NUM_RE.match(dirname)
    if m:
        return int(m.group(1))
    if dirname.strip().lower() == "specials":
        return 0
    return None


def parse_episode_number(filename: str):
    for pat in EP_PATTERNS:
        m = pat.search(filename)
        if m:
            return int(m.group(1)), int(m.group(2)), True
    guess = guessit(filename)
    if "season" in guess and "episode" in guess:
        return int(guess["season"]), int(guess["episode"]), True
    for pat in EP_ONLY_PATTERNS:
        m = pat.search(filename)
        if m:
            return 1, int(m.group(1)), False
    if "episode" in guess and isinstance(guess["episode"], int):
        return 1, guess["episode"], False
    return None, None, False


def looks_like_show_dir(dirpath: str) -> bool:
    for root, _, files in os.walk(dirpath):
        rel = os.path.relpath(root, dirpath)
        parts = [] if rel == "." else rel.split(os.sep)
        if parts and not all(SEASON_DIR_RE.match(p) for p in parts):
            continue
        for f in files:
            if os.path.splitext(f)[1].lower() not in VIDEO_EXTS:
                continue
            s, e, _ = parse_episode_number(f)
            if s is not None and e is not None:
                return True
    return False


def has_direct_video_files(dirpath: str) -> bool:
    for _, _, files in os.walk(dirpath):
        for f in files:
            if os.path.splitext(f)[1].lower() in VIDEO_EXTS:
                return True
    return False


def rename_file(old_path: str, new_name: str, apply: bool):
    new_name = sanitize(new_name)
    new_path = os.path.join(os.path.dirname(old_path), new_name)
    if old_path == new_path:
        print(f"  [skip, already correct] {os.path.basename(old_path)}")
        return
    tag = "[RENAME]" if apply else "[DRY-RUN]"
    print(f"  {tag} {os.path.basename(old_path)}\n           -> {new_name}")
    if apply:
        case_only = old_path != new_path and old_path.lower() == new_path.lower()
        if not case_only and os.path.exists(new_path):
            print(f"           !! target already exists, skipping to avoid overwrite")
            return
        try:
            if case_only:
                tmp_path = new_path + ".tmp_rename"
                os.rename(old_path, tmp_path)
                os.rename(tmp_path, new_path)
            else:
                os.rename(old_path, new_path)
        except OSError as exc:
            print(f"           !! rename failed ({exc}), skipping")


def handle_movie_file(tmdb: Tmdb, path: str, apply: bool):
    fname = os.path.basename(path)
    ext = os.path.splitext(fname)[1]
    guess = guessit(fname)
    title = guess.get("title")
    year = str(guess.get("year")) if guess.get("year") else None
    if not title:
        print(f"  [!] could not guess title for '{fname}', skipping")
        return
    part = guess.get("part")
    search_title = f"{title} Part {part}" if part else title
    result = tmdb.search_movie(search_title, year)
    if not result:
        print(f"  [!] TMDB found nothing for '{title}' ({year}), skipping")
        return
    real_title = result["title"]
    release_year = (result.get("release_date") or "")[:4] or "0000"
    new_name = f"{real_title} ({release_year}){ext}"
    rename_file(path, new_name, apply)


def _find_continuation_season(tmdb: Tmdb, tv_id: int, missing_season: int, found_episodes: dict, season_cache: dict):
    prior = missing_season - 1
    if prior < 1:
        return None
    if prior not in season_cache:
        try:
            season_cache[prior] = tmdb.get_season(tv_id, prior)
        except requests.HTTPError:
            season_cache[prior] = None
    prior_data = season_cache[prior]
    if not prior_data:
        return None
    prior_total = len(prior_data.get("episodes", []))
    prior_found = len(found_episodes.get(prior, set()))
    if prior_total > prior_found:
        return prior, prior_found
    return None


def handle_series_dir(tmdb: Tmdb, show_dir: str, apply: bool):
    show_name_folder = os.path.basename(show_dir.rstrip("/"))
    query_name = re.sub(r"\s*\(\d{4}\)\s*$", "", show_name_folder).strip()

    tv = tmdb.search_tv(query_name)
    if not tv:
        print(f"[!] TMDB found no show for '{query_name}', skipping folder")
        return
    tv_id = tv["id"]
    real_show_name = tv["name"]
    print(f"\n=== {show_name_folder} -> matched TMDB show '{real_show_name}' (id {tv_id}) ===")

    season_cache = {}
    found_episodes = {}
    season_remap = {}
    for root, dirs, files in os.walk(show_dir):
        dirs.sort(key=lambda d: (season_from_dirname(d) if season_from_dirname(d) is not None else 999, d))

        dir_season = None
        if os.path.normpath(root) != os.path.normpath(show_dir):
            dir_season = season_from_dirname(os.path.basename(root))

        for f in sorted(files):
            ext = os.path.splitext(f)[1].lower()
            if ext not in VIDEO_EXTS:
                continue
            old_path = os.path.join(root, f)
            season, episode, season_explicit = parse_episode_number(f)

            if dir_season is not None and episode is not None:
                if season_explicit and season != dir_season:
                    if dir_season not in season_cache:
                        try:
                            season_cache[dir_season] = tmdb.get_season(tv_id, dir_season)
                        except requests.HTTPError:
                            season_cache[dir_season] = None
                    if season_cache.get(dir_season):
                        print(f"  [!] '{f}' looks like S{season:02d} but sits in the "
                              f"'{os.path.basename(root)}' folder - using S{dir_season:02d}")
                        season = dir_season
                    else:
                        print(f"  [i] '{f}' looks like S{season:02d}, and the "
                              f"'{os.path.basename(root)}' folder's season ({dir_season}) doesn't "
                              f"exist on TMDB - trusting the filename as already correct")
                else:
                    season = dir_season
            elif episode is not None and not season_explicit:
                file_title = guessit(f).get("title") or ""
                suffix = ""
                if file_title.lower().startswith(query_name.lower()):
                    suffix = file_title[len(query_name):].strip(" -_")
                matched_season = tmdb.match_season_by_name(tv_id, suffix) if suffix else None
                if matched_season is not None:
                    print(f"  [i] '{f}' has no season marker, but title suffix "
                          f"'{suffix}' matched TMDB season {matched_season}")
                    season = matched_season
                else:
                    print(f"  [?] '{f}' has no season marker and no folder to infer one from - "
                          f"assuming season {season}, please verify manually")

            if episode is not None and EPISODE_OFFSET:
                print(f"  [i] '{f}': shifting episode {episode} -> {episode + EPISODE_OFFSET} "
                      f"(--episode-offset {EPISODE_OFFSET})")
                episode += EPISODE_OFFSET

            if season is None:
                print(f"  [i] '{f}' is not an episode, treating as a movie")
                handle_movie_file(tmdb, old_path, apply)
                continue

            if season in season_remap:
                target_season, offset = season_remap[season]
                season, episode = target_season, episode + offset

            if season not in season_cache:
                try:
                    season_cache[season] = tmdb.get_season(tv_id, season)
                except requests.HTTPError:
                    season_cache[season] = None
                    remap = _find_continuation_season(tmdb, tv_id, season, found_episodes, season_cache)
                    if remap:
                        target_season, offset = remap
                        season_remap[season] = (target_season, offset)
                        print(f"  [i] TMDB has no season {season} for this show, but season "
                              f"{target_season} has more episodes than found locally so far - "
                              f"treating '{os.path.basename(root)}' as a continuation of season "
                              f"{target_season} (shifting episode numbers by {offset})")
                        season, episode = target_season, episode + offset
                    else:
                        print(f"  [!] TMDB has no season {season} for this show, skipping")
            season_data = season_cache.get(season)
            if not season_data:
                continue

            ep_data = next(
                (e for e in season_data.get("episodes", []) if e["episode_number"] == episode),
                None,
            )
            if not ep_data:
                print(f"  [!] no episode {episode} found in season {season}, skipping '{f}'")
                continue

            found_episodes.setdefault(season, set()).add(episode)
            ep_title = ep_data["name"]
            new_name = f"S{season:02d}E{episode:02d} - {ep_title}{ext}"
            rename_file(old_path, new_name, apply)

    incomplete_seasons = []
    for season, season_data in season_cache.items():
        if not season_data:
            continue
        expected = sorted(e["episode_number"] for e in season_data.get("episodes", []) if e["episode_number"] > 0)
        found = found_episodes.get(season, set())
        missing_eps = [e for e in expected if e not in found]
        if missing_eps:
            incomplete_seasons.append((season, len(found), len(expected), missing_eps))

    try:
        details = tmdb.get_tv_details(tv_id)
    except requests.HTTPError:
        details = None
    missing_seasons = []
    if details:
        tmdb_seasons = sorted(
            s["season_number"] for s in details.get("seasons", []) if s["season_number"] > 0
        )
        found_seasons = sorted(season_cache.keys())
        missing_seasons = [s for s in tmdb_seasons if s not in found_seasons]

    if missing_seasons or incomplete_seasons:
        SEASON_REPORT.append((real_show_name, sorted(season_cache.keys()), missing_seasons, incomplete_seasons))


def process_movie_folder(tmdb: Tmdb, folder: str, apply: bool):
    print(f"\n--- movie folder: {os.path.basename(folder.rstrip(os.sep))} ---")
    for r, _, files in os.walk(folder):
        for f in sorted(files):
            if os.path.splitext(f)[1].lower() in VIDEO_EXTS:
                handle_movie_file(tmdb, os.path.join(r, f), apply)


def process_dir(tmdb: Tmdb, root: str, apply: bool, mode: str):
    for entry in sorted(os.listdir(root)):
        full_path = os.path.join(root, entry)

        if os.path.isfile(full_path):
            if os.path.splitext(entry)[1].lower() not in VIDEO_EXTS:
                continue
            if mode == "series":
                continue
            print(f"\n--- movie file: {entry} ---")
            handle_movie_file(tmdb, full_path, apply)
            continue

        if not os.path.isdir(full_path):
            continue

        if mode == "series":
            is_show = True
        elif mode == "movies":
            is_show = False
        else:
            is_show = looks_like_show_dir(full_path)

        if is_show:
            handle_series_dir(tmdb, full_path, apply)
        elif mode != "series" and mode != "auto":
            process_movie_folder(tmdb, full_path, apply)
        elif looks_like_show_dir_below(full_path) or not has_direct_video_files(full_path):
            process_dir(tmdb, full_path, apply, mode)
        else:
            process_movie_folder(tmdb, full_path, apply)


def looks_like_show_dir_below(dirpath: str) -> bool:
    try:
        children = sorted(os.listdir(dirpath))
    except OSError:
        return False
    for child in children:
        child_path = os.path.join(dirpath, child)
        if os.path.isdir(child_path) and looks_like_show_dir(child_path):
            return True
    return False


def main():
    parser = argparse.ArgumentParser(description="Rename movies/TV episodes using TMDB metadata")
    parser.add_argument("root", help="Root folder containing your media")
    parser.add_argument("--api-key", default=os.environ.get("TMDB_API_KEY"),
                         help="TMDB v3 API key (or set TMDB_API_KEY env var)")
    parser.add_argument("--apply", action="store_true",
                         help="Actually rename files. Without this flag, it's a dry run.")
    parser.add_argument("--mode", choices=["auto", "movies", "series"], default="auto",
                         help="Force treating everything as movies or series (default: auto-detect)")
    parser.add_argument("--episode-offset", type=int, default=0,
                         help="Add this to every parsed episode number before matching TMDB. "
                              "For fansub batches that restart numbering per cour/arc (e.g. a "
                              "release numbered '_01_' onward that's really episode 25+). Point "
                              "the script at an isolated batch when using this - it applies to "
                              "every file processed in the run.")
    args = parser.parse_args()

    if not args.api_key:
        sys.exit("ERROR: no TMDB API key provided. Use --api-key or set TMDB_API_KEY.")

    global EPISODE_OFFSET
    EPISODE_OFFSET = args.episode_offset

    tmdb = Tmdb(args.api_key)
    root = args.root

    if not os.path.isdir(root):
        sys.exit(f"ERROR: {root} is not a directory")

    if not args.apply:
        print("*** DRY RUN - no files will be changed. Pass --apply to actually rename. ***\n")

    if args.mode == "auto" and looks_like_show_dir(root):
        handle_series_dir(tmdb, root, args.apply)
    else:
        process_dir(tmdb, root, args.apply, args.mode)

    shows_missing_seasons = [s for s in SEASON_REPORT if s[2]]
    shows_missing_episodes = [s for s in SEASON_REPORT if s[3]]

    if shows_missing_seasons:
        print("\n\n=== Missing seasons (TMDB has them, none found locally) ===")
        for show_name, found_seasons, missing_seasons, _ in shows_missing_seasons:
            found_str = ", ".join(str(s) for s in found_seasons) or "none"
            missing_str = ", ".join(str(s) for s in missing_seasons)
            print(f"  {show_name}: local seasons [{found_str}], TMDB also has season(s) [{missing_str}]")

    if shows_missing_episodes:
        print("\n\n=== Missing episodes (within seasons you do have) ===")
        for show_name, _, _, incomplete_seasons in shows_missing_episodes:
            print(f"\n{show_name}:")
            for season, found_count, total_count, missing_eps in incomplete_seasons:
                missing_str = ", ".join(str(e) for e in missing_eps)
                print(f"  Season {season}: found {found_count}/{total_count} episodes, "
                      f"missing episode(s) [{missing_str}]")


if __name__ == "__main__":
    main()
