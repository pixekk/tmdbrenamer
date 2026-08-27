TMDB RENAMER
============

A small Python script that scans a media folder and renames your movie and
TV episode files using metadata from TMDB (The Movie Database).

It turns messy names like this:

    Star Wars A New Hope.mkv
    the hateful eight (2015).mkv
    Berserk ep01 'The Black Swordsman'.mkv
    Andor\S01\s01e01 - Kassa.mkv

into clean, consistent ones:

    Star Wars (1977).mkv
    The Hateful Eight (2015).mkv
    Berserk\S01\S01E01 - The Black Swordsman.mkv
    Andor\S01\S01E01 - Kassa.mkv


1. INSTALL
----------

You need Python 3.10+ and two packages:

    pip install requests guessit


2. GET A FREE TMDB API KEY
---------------------------

1. Sign up at https://www.themoviedb.org/
2. Go to Settings -> API (https://www.themoviedb.org/settings/api) and
   request a key. Choose the "API Read Access - v3 auth" key. It's instant
   and free.
3. Make the key available to the script, one of two ways:

   a) Set it as an environment variable (recommended). In PowerShell:

        # this terminal session only:
        $env:TMDB_API_KEY = "your_v3_api_key"

        # OR permanently:
        setx TMDB_API_KEY "your_v3_api_key"

      IMPORTANT: setx only affects NEW terminal windows. The window you ran
      setx in will not see the value - close it and open a new one. You can
      check it worked with:

        echo $env:TMDB_API_KEY

   b) Or just pass it directly every time with --api-key (see below).


3. RUN IT
---------

ALWAYS DO A DRY RUN FIRST. Without --apply, nothing on disk is touched -
it only prints what it WOULD rename:

    python rename.py Z:\

Read through the output. If it looks right, add --apply to actually rename
the files:

    python rename.py Z:\ --apply


HOW IT NAMES THINGS
--------------------

    Movies:   Title (Year).ext
    Episodes: S01E05 - Episode Title.ext

Characters that aren't allowed in filenames (\ / : * ? " < > |) are
stripped automatically.


FOLDER LAYOUT IT UNDERSTANDS
------------------------------

Just point the script at a folder - it looks at everything inside and
figures out on its own whether each item is a movie, a TV show, or a
"wrapper" folder it should look inside of. All of these work:

A whole drive with wrapper folders (point it at Z:\):

    Z:\
      Movies\
        The Matrix.mkv
        Inception.mkv
      Series\
        Andor\
          S01\   s01e01 ...
          S02\   s02e01 ...
        Breaking Bad\
          Season 01\   s01e01 ...

A single show folder (episodes directly inside it, or inside
"Season NN" / "S01" subfolders):

    Breaking Bad\
      Season 01\
        s01e01 whatever.mkv
        s01e02 whatever.mkv
      Season 02\

A flat folder of movies:

    Movies\
      Some.Random.Movie.2019.x264.mkv
      Another Movie (2004).mp4

How an episode is recognized - any of these patterns in the filename:

    S01E05  /  s01e05
    1x05
    ep01  /  episode 1     (assumes season 1 - correct for single-season
                             shows, e.g. the 1997 Berserk anime)

A folder only counts as ONE show if its episodes sit directly inside it,
or inside "Season NN" / "S01" / "Specials" subfolders. That's what stops a
library folder like Series\ (whose episodes live inside per-show
subfolders) from being mistaken for one giant TV show.

If a video file inside a show folder isn't an episode (e.g. a bonus movie),
it gets renamed as a movie instead of being skipped.


OPTIONS
-------

    python rename.py <root> [--apply] [--mode auto|movies|series] [--api-key KEY]

    <root>            Folder to scan (required)
    --apply           Actually rename files. Without this flag, it's a dry
                       run and nothing changes.
    --mode auto       Default. Auto-detects movies vs. TV shows per folder.
    --mode movies     Force: treat everything as movies.
    --mode series     Force: treat every top-level folder as a TV show.
    --api-key KEY     TMDB v3 key (overrides the TMDB_API_KEY env var).

Examples:

    # Preview the whole drive, change nothing
    python rename.py Z:\

    # Actually rename everything on the drive
    python rename.py Z:\ --apply

    # Just the TV library, just the movie library
    python rename.py Z:\Series --apply --mode series
    python rename.py Z:\Movies --apply --mode movies

    # Pass the key directly instead of using an env var
    python rename.py Z:\ --apply --api-key abcdef123456


SAFETY NOTES
------------

- Dry run is the default. You must add --apply to change anything.
- It never overwrites a file. If the new name already exists, that file
  is skipped.
- There's no undo log, so always read the dry-run output before applying.
  In practice mistakes are recoverable anyway: episode files keep their
  SxxEyy number even if matched to the wrong show, so re-running against
  the correct folder fixes the name.
- Matching isn't perfect. TMDB search results are ordered by popularity;
  the script prefers an exact title match, but an odd or misspelled
  filename can still match the wrong thing (e.g. a "making of" featurette
  instead of the movie itself). Skim the dry-run output before applying.


TROUBLESHOOTING
----------------

"ERROR: no TMDB API key provided"
    The environment variable isn't set in THIS terminal window. Either set
    $env:TMDB_API_KEY again in this window, or pass --api-key.

A show or movie matched the wrong title
    Rename the folder/file to match the real title as closely as possible
    - exact matches are preferred over popularity.

"could not detect season/episode" for a file
    The filename has no recognizable episode pattern, so it's treated as
    a movie instead.

Everything in one folder got renamed to the same title
    You likely forced --mode movies or --mode series on a folder that
    contains a mix, or on a "wrapper" folder (like Series\) that holds
    multiple separate shows. Use --mode auto (the default) and point the
    script one level higher (or lower) so each item classifies correctly.
