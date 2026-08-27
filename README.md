# tmdb-renamer

A small Python script that scans a media folder and renames your **movie** and
**TV episode** files based on metadata from [TMDB](https://www.themoviedb.org/)
(The Movie Database).

It turns messy names like this:

```
Star Wars A New Hope.mkv
the hateful eight (2015).mkv
Berserk ep01 'The Black Swordsman'.mkv
Andor/S01/s01E01 - Kassa.mkv
```

into clean, consistent ones:

```
Star Wars (1977).mkv
The Hateful Eight (2015).mkv
Berserk/S01E01 - The Black Swordsman.mkv
Andor/S01/S01E01 - Kassa.mkv
```

> **Why TMDB and not "the IMDb API"?** IMDb has no real public API. TMDB is
> free, instant to sign up for, and returns both movie titles and per-episode TV
> titles.

---

## 1. Install

You need Python 3.10+ and two packages:

```bash
pip install requests guessit
```

## 2. Get a free TMDB API key

1. Sign up at <https://www.themoviedb.org/>.
2. Go to **Settings → API** (<https://www.themoviedb.org/settings/api>) and
   request a key. Choose the **API Read Access — v3 auth** key. It's instant.
3. Make the key available to the script. Two options:

   **Set it as an environment variable (recommended).** In PowerShell:

   ```powershell
   # this session only:
   $env:TMDB_API_KEY = "your_v3_api_key"

   # OR permanently (then open a NEW terminal for it to take effect):
   setx TMDB_API_KEY "your_v3_api_key"
   ```

   > `setx` only affects **new** terminals — the window you run it in won't see
   > the value until you reopen it. Verify with `echo $env:TMDB_API_KEY`.

   **Or pass it on the command line** each time with `--api-key`.

## 3. Run it

**Always dry-run first.** Without `--apply`, nothing is renamed — it just prints
what it _would_ do:

```bash
python rename.py Z:\
```

Review the output. When it looks right, add `--apply` to actually rename:

```bash
python rename.py Z:\ --apply
```

---

## How it names things

| Type    | Result                       |
| ------- | ---------------------------- |
| Movie   | `Title (Year).ext`           |
| Episode | `S01E05 - Episode Title.ext` |

Illegal filename characters (`\ / : * ? " < > |`) are stripped automatically.

## Folder layout it understands

Point the script at any folder. It looks at each item **inside** that folder and
decides, on its own, whether it's a movie, a TV show, or a **wrapper folder** it
should descend into. So all of these work:

**A whole drive with wrapper folders** (point it at `Z:\`):

```
Z:\
├── Movies\
│   ├── The Matrix.mkv
│   └── Inception.mkv
└── Series\
    ├── Andor\
    │   ├── S01\  s01e01 ...
    │   └── S02\  s02e01 ...
    └── Breaking Bad\
        └── Season 01\  s01e01 ...
```

**A single show folder** (episodes directly inside, or in `Season NN` / `S01`
subfolders):

```
Breaking Bad\
├── Season 01\
│   ├── s01e01 whatever.mkv
│   └── s01e02 whatever.mkv
└── Season 02\
```

**A flat folder of movies:**

```
Movies\
├── Some.Random.Movie.2019.x264.mkv
└── Another Movie (2004).mp4
```

### How episodes are detected

A file is treated as an episode if its name contains any of:

- `S01E05` / `s01e05`
- `1x05`
- `ep01`, `episode 1` → assumed to be **season 1** (correct for single-season
  shows like the 1997 _Berserk_ anime)

A show folder is only treated as **one show** if its episodes sit directly
inside it or inside `Season NN` / `S01` / `Specials` subfolders. This is what
stops a library folder like `Series\` (whose episodes live under per-show
subfolders) from being mistaken for one giant show.

A non-episode video file sitting inside a show folder (e.g. a franchise movie)
is renamed as a **movie** rather than skipped.

---

## Options

```
python rename.py <root> [--apply] [--mode auto|movies|series] [--api-key KEY]
```

| Flag            | Meaning                                             |
| --------------- | --------------------------------------------------- |
| `<root>`        | Folder to scan (required).                          |
| `--apply`       | Actually rename. **Without this it's a dry run.**   |
| `--mode auto`   | Default. Auto-detect movies vs. series per folder.  |
| `--mode movies` | Treat everything as movies.                         |
| `--mode series` | Treat every top-level folder as a TV show.          |
| `--api-key KEY` | TMDB v3 key (overrides the `TMDB_API_KEY` env var). |

### Examples

```bash
# Preview the whole drive
python rename.py Z:\

# Rename everything
python rename.py Z:\ --apply

# Only the TV library, only the movie library
python rename.py Z:\Series --apply --mode series
python rename.py Z:\Movies --apply --mode movies

# Pass the key inline instead of using an env var
python rename.py Z:\ --apply --api-key abcdef123456
```

---

## Safety notes

- **Dry run is the default.** You have to opt in to changes with `--apply`.
- **It never overwrites.** If the target name already exists, that file is
  skipped.
- **There is no undo log.** Renames aren't recorded, so always eyeball the dry
  run first. (Renames are recoverable in practice, because episode files keep
  their `SxxEyy` number — re-running against the correct folder re-matches them.)
- **Matching isn't perfect.** TMDB returns results by popularity; the script
  prefers an exact-title match, but an ambiguous or misspelled filename can
  still match the wrong entry (e.g. a "making-of" featurette). Spot-check the
  dry-run output before applying.

## Troubleshooting

| Symptom                                       | Cause / fix                                                                                     |
| --------------------------------------------- | ----------------------------------------------------------------------------------------------- |
| `ERROR: no TMDB API key provided`             | Env var not set in _this_ terminal. Set `$env:TMDB_API_KEY` or use `--api-key`.                 |
| A show matched the wrong title                | Rename the folder to the exact show name; exact matches are preferred.                          |
| `could not detect season/episode`             | The filename has no recognizable episode number; it's handled as a movie.                       |
| Everything under one folder got the same name | You pointed it at a single show/movie folder in `--mode` that forces a type. Use `--mode auto`. |
