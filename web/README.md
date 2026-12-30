# The project page

This page explains the project, and is made to be presented live on a shared screen. It is built with [Astro](https://astro.build) into static files, and [`cd.yml`](../.github/workflows/cd.yml) publishes it at <https://rodrigofdzr.github.io/manufacturing-data-intelligence/>.

It opens with the project, its author and the problem. Then it tells a story: a file with mistakes arrives, the plant behind it becomes the classes of the core, the first row is followed until it becomes a count, and the figures at the end can be trusted. Each step shows one idea, next to a `PlantSnapshot` panel that stays on screen. It starts empty, and gets a line for a machine and a place for a product only when a row brings one. The colors are Bosch's: blue is always the row, green a good part, purple a defective one, and red always a problem. When a row is counted, its `CycleEvent` empties into the panel, one group of values for each press of Next. The fields that decide what happens to the row have a strong color, and the others are light. A word from the glossary is explained on the slide that needs it.

The last scene is for the visitor: the sample, or a file of their own, gives every metric and its snapshot.

| Key | What it does |
|---|---|
| Right, or Page Down | Next step |
| Left, or Page Up | Previous step |
| Down and Up | Next and previous question, in the metrics and API scenes |

The address keeps the step. For example, `#model.2` opens the second step of the model.

Python code appears only where the code itself is the point. Everywhere else a rule in plain words links to it.

The color values come from the stylesheets of bosch.com. The figures, code snippets and diagrams come from `scripts/page_data.py`, through `scripts/export_page_data.py`, so the page can't fall behind the project. That script also asks the API for the answers that the API scene shows.

## Commands

You need [uv](https://docs.astral.sh/uv/) and npm. Run these in this folder:

```sh
npm install      # once
npm run dev      # http://localhost:4321/manufacturing-data-intelligence, updated as you edit
npm run build    # writes the page to dist/
npm run preview  # builds the page, then serves it at the same address
```

Each `npm run` command exports the data first. If you change the Python code while `npm run dev` is running, run `npm run data` to export it again.

The sample always works. To upload a file from the local page, start the API too, in the folder above this one. It keeps uploads in memory only:

```sh
ALLOWED_ORIGINS=http://localhost:4321 uv run uvicorn --factory manufacturing_data_intelligence.api.app:create_app
```

Astro needs Node 22.23.4 or later. The `node` package in `package.json` gives this folder its own copy, so the one on your computer doesn't change. `npm install` itself still runs on the computer's Node and may warn about its version.
