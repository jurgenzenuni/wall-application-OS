# Scenary

Scenary is a Django wallpaper app for discovering, creating, and sharing backgrounds. Preview a wallpaper on your device, adjust the crop, and download it at the size you need.

I originally built this app for a client and now maintain this fork of the [original project](https://github.com/liamCarra/wall-application-OS).

[![Scenary homepage with a mountain lake background, category carousel, and trending wallpapers](src/app/static/images/ui/homeui.png)](src/app/static/images/ui/homeui.png)

## Screenshots

Select any screenshot to view it at full size. The profile and Studio screenshots use a sample account.

| Editor’s Picks | Explore |
| --- | --- |
| [![Featured wallpapers and the Studio banner](src/app/static/images/ui/homeui2.png)](src/app/static/images/ui/homeui2.png) | [![Landscape search results with filters and a masonry grid](src/app/static/images/ui/galleryui.png)](src/app/static/images/ui/galleryui.png) |
| **Profile** | **Scenary Studio** |
| [![Sample profile with a custom cover, uploads, favorites, and collections](src/app/static/images/ui/profui.png)](src/app/static/images/ui/profui.png) | [![AI wallpaper prompt, aspect ratio controls, and example artwork](src/app/static/images/ui/aiui.png)](src/app/static/images/ui/aiui.png) |

## Features

- Search by keyword or creator and filter by resolution, orientation, color, and source.
- Upload wallpapers privately or publish them to the community.
- Customize your profile, follow creators, and organize favorites into collections.
- Generate AI wallpapers in Studio with style presets and multiple aspect ratios.
- Preview, crop, download, and share wallpapers.
- Join forum discussions, request wallpapers, and share your creations.
- Browse on desktop or mobile in light or dark mode.

## Bulk image import

Place images in `image_import/images/` and add a row for each image to
`image_import/manifest.csv`. The CSV must have `filename` and `keywords` columns;
put comma-separated keywords in quotes, for example:

```csv
filename,keywords
black-cat.webp,"cat, black cat, animal"
honda.jpg,"car, honda, automobile"
```

From the `src` directory, validate the batch first, then import it. Add
`--username YOUR_WALLIFY_USERNAME` if you want the images associated with an
existing account; omit it to leave them unlinked:

```powershell
python manage.py import_images --dry-run
python manage.py import_images
```

The command converts images to JPEG, uploads them under unique filenames in the
S3 `images/` folder, and stores each image key and its keywords in Postgres.
The local `image_import/` folder is git-ignored. Only files listed in the CSV
are imported. `image_import/import_results.csv` records the import state, so a
rerun skips completed files and retries failed or interrupted ones.
