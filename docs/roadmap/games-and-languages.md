---
description: "Karni's plan for the next release, 0.9.0: the remaining game milestones (platformer and puzzle starters with a level format, game.yaml and karni build for games, live operations, distribution, arena starters, multiplayer) and translated content for sites, games and the staff app."
---

# Roadmap: games and languages (0.9.0)

Karni makes web apps and web games on one base. 0.7.0 shipped the first six
game milestones: the game-first project kind, the simulation core, scenes and
the UI kit, the 2D layer, assets and sound, and the runner starter
([building games](../game.md)). 0.8.0 holds the fixes the site reports asked
for and adds no game features.

The items below are planned for 0.9.0. No date is promised: a release ships
when its items are done and tested. Until then, everything here is a plan, not
a feature, and the [stability promise](../stability.md) does not cover it.
Each item ships as [experimental](../stability.md#experimental-names) first.

## Items

Status is one of planned, in progress or done. A dependency means the item
cannot start before the item it names is done.

### Games

| Item | Goal | Depends on | Status |
|---|---|---|---|
| M7 | A platformer and a puzzle starter, the level format, a level validator, a playthrough test and a level preview page. | M6 (0.7.0) | in progress (built, not released) |
| M8 | `game.yaml` and `karni build` for games, `karni make scene`, `entity` and `level`, the game checks, the agent rules and procedure for a new game. | M7 | planned |
| M9 | Live operations: event windows, flags, analytics rollups, funnel and retention pages, share codes and challenges, replay checks. | M8 | planned |
| M10 | Distribution: a hub page on the site side, the installable web build, a game as a part of an app. | M8 | planned |
| M11 | Arena and snake-like starters, and a quality pass over every starter. | M8 | planned |
| M12 | Multiplayer matches and a card starter. | M8 | planned |

### Languages

0.8.0 makes menus, sitemap.xml and the SEO checks right on a site in several
languages, and stops a project at start-up when a language code would break
the admin (`karni.E971`, see [the admin](../admin.md#languages)). The text of
the content itself is still one text per field. These steps add translated
content:

| Item | Goal | Depends on | Status |
|---|---|---|---|
| L1 | One translation pattern in core: translated model fields, the API in the request's language with a fallback, and karni-site's blocks, menus and pages in several languages with hreflang alternates. | none | in progress |
| L2 | Language packs for games, on the UI kit's strings table. | L1, M8 | planned |
| L3 | The React staff app in several languages: `@karni/ui`'s words from one strings table, a language switch, translated fields in forms. | L1 | planned |

## What does not change

The plan keeps Karni's rules: everything is a versioned dependency, every
abstraction has an escape hatch, and a game or a language feature with a
meaningful memory cost or a separate service is a module, not core. An
existing project needs no change to stay on 0.8.0, and 0.9.0 will come with
migration notes for what an upgrading project sees, as
[0.8.0's](../migrations/0.8.md) do.
