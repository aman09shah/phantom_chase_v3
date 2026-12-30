# Better visuals: images as well as drawn shapes

Asked on 31 Dec (checklist #84, for the redesign in #83): the Cyber Gun, the Heli Bomber and the city behind the run,
in every mode, using images where they do it better than shapes drawn in code. Prices and licences are as the linked
pages gave them that day: check a licence again before anything from it ships.

## What to do
1. **The city: paint it the way the main menu's is painted.** `tools/make_menu_city.py` already paints image layers, and
   `phantom_chase/menu_city.py` scrolls them. It fits the run as it is: below, today's city on the left and the menu's on
   the right, on the same three moments of a run. What is left is a set for each of the five districts, with each one's
   own colours, landmark and hour, as bright as the run is now (a bright sky is part of the game).

   ![Today's city and the menu's, behind the same run](city-now-and-menu.jpg)

2. **The Cyber Gun and the Heli Bomber: model each once in Blender and render it to frames.** Turning, firing, taking
   damage and being lit from one side all come from one model, at any size, in the game's own shapes and colours. Drawn
   shapes stay for what has to follow the play: the aiming line, the bomb's ring, the glow.
3. **Not a bought or downloaded art pack for the city.** Nearly all are pixel art, which would not go with the droid, the
   Phantom or the menus, and many forbid passing the files on, which a public repository does.

The order: one district's city first, played, then the other four; then the Cyber Gun; then the Heli Bomber.

## What was found
### Art free to use
| What | Licence | For this game |
|---|---|---|
| [Warped City 2](https://opengameart.org/content/warped-city-2), [Warped City](https://ansimuz.itch.io/warped-city) | CC0 (the first one's music is not) | Pixel art. Good to study: how few layers it takes, and how each is lit |
| [Skyline Background](https://opengameart.org/content/skyline-background) | CC0 | A plain far layer |
| [Cyberpunk Street Environment](https://opengameart.org/content/cyberpunk-street-environment), [CraftPix cyberpunk backgrounds](https://opengameart.org/content/cyberpunk-backgrounds-pixel-art) | Credit needed | Pixel art |
| [PixelFranek's looping city](https://pixelfranek.itch.io/parallax-city-looping), [SeeOne's Urban Skyline](https://seeone.itch.io/urbanskyline) | Free to use, not to pass on | Not in a public repository. Urban Skyline has day, dusk and night of one city: the idea to copy |
| [Quaternius Sci-Fi MegaKit](https://quaternius.com/packs/modularscifimegakit.html), [Sci-Fi Essentials](https://quaternius.com/packs/scifiessentialskit.html) | CC0, 3D | The best find: guns, robots and city parts to start a model from and render |

### Tools
| What | For |
|---|---|
| Blender, already set up here, with [Sprite Sheet Generator](https://extensions.blender.org/add-ons/sprite-sheet-generator/) or [blender-sprite-render](https://github.com/coreway-labs/blender-sprite-render) | A model to a sheet of frames in one step. Free |
| [2DFactory](https://superhivemarket.com/products/2dfactory) | The same, with maps to light sprites in the game. Paid; not needed yet |
| [pygame with ModernGL](https://slicker.me/python/pygame-moderngl.html), [pygame-shaders](https://pygame-shaders.readthedocs.io), [pygame-render](https://github.com/MarkelZ/pygame-render) | Real glow and light on the graphics card. It changes how every frame reaches the screen, so only if painted glow is not enough |
| [An Aseprite connector](https://github.com/C0wRat/aseprite-mcp) and [plugin](https://github.com/OpenScaleOrg/Aseprite-Plugin) for Claude | Pixel art, in a paid program. Not this game's look |

### Pictures made by AI
| What | Terms | Notes |
|---|---|---|
| [FLUX.2 klein 4B](https://huggingface.co/black-forest-labs/FLUX.2-klein-4B) | Apache 2.0, commercial use allowed | Runs on a graphics card of 8 to 13 GB; sources disagree on which |
| [Qwen-Image-Layered](https://qwen-image.net/layered) | Not confirmed | Splits a picture into see-through layers, which is what a scrolling city needs |
| [Ludo.ai and others compared](https://ludo.ai/compare/best-ai-image-generators-for-game-art) | By plan | Written by one of the tools it compares |

Best kept for ideas to paint from, not for what ships: matching layers, loops and one look across five districts are what
these are worst at, and who owns the result is less clear.

### What makes a side-scroller readable
- [Squint at it](https://gamedeveloper.com/art/sexy-tiles-sidescrollers): what you must not touch, what you stand on and what is only scenery should still
  come apart. Here that means the brightest edges belong to the street, and the city's lights stay smaller and softer.
- [How Sable was made readable](https://www.gamedeveloper.com/marketing/how-shedworks-refined-the-art-of-sable-in-pursuit-of-readability): details are taken out where the player looks, not added.
- In the picture above the menu's signs sit at the height of the lowest ledges. In a run they should go higher or softer.
