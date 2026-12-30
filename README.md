# Liandrys2

A League of Legends damage calculator that simulates the fight instead of adding up tooltips. Pick two champions with their levels, items, runes and summoner spells, click a combo together, and see the damage over time.

![Lux against Annie: both champions' actions on a timeline, with the damage chart below](docs/images/combo.png)

## 🚀 Features

**Fight**
- Each champion has a lane on a shared timeline, so both sides can act at the same time.
- The simulation runs in the game server's 0.033 s ticks and covers cast times, cooldowns, missile flight times, crowd control, buffs, damage over time and pets.
- Charts show damage dealt, damage taken, healing and shielding, split by ability, damage type or item.
- Hovering the chart shows both champions' stats at that moment.

**Setup**
- Items, runes, summoner spells, ability points and role quests, with an item shop modeled on the one in the game.
- Tooltips are filled with the numbers of the current build.

![The setup of Lux: abilities, items, runes, stats and the item shop](docs/images/setup.png)

**Comparison**
- Put two variants of a side next to each other: another build, another combo or another patch.
- See how much each item adds to the fight, also relative to its gold cost.

## ⚠️ Project status

Liandrys2 is in development and there is no public version yet. The simulation, the admin side and the user interface work. What is missing is data: most abilities, items and runes still have to be entered and checked before they can be simulated.

Next come AI-assisted drafts to speed that up, then the data entry itself. The plan is in [ROADMAP.md](ROADMAP.md).

## ⚙️ How it works

```mermaid
flowchart LR
    sources["Data Dragon<br>CommunityDragon<br>League wiki"] --> loader[Patch loader]
    loader --> db[(MongoDB)]
    editor[Admin editor] <--> db
    db --> simulation[Simulation]
    ui[User UI] <--> simulation
```

1. The **loader** fetches each patch's champions, items, runes and summoner spells, and marks what changed.
2. The sources have the numbers, but not in a form that says what an ability *does*. That part is entered in the **admin editor** as rules: a trigger, conditions and actions, with formulas for the values.
3. The **simulation** plays the combo with these rules and returns every effect with its time.

| Part | Built with |
| --- | --- |
| Backend | Python, FastAPI, Pydantic |
| Frontend | Vue 3, TypeScript, Tailwind CSS, Vite |
| Database | MongoDB (Motor) |
| Infrastructure | Docker Compose |

The user side and the admin side each have their own API and frontend.

## 🛠️ Running it locally

> [!WARNING]
> The setup is for development only: there is no login, and the database password is in the compose file. Don't expose it to the internet.

You need Docker with Docker Compose.

```bash
git clone https://github.com/KevinPoehlmann/Liandrys2.git
cd Liandrys2
docker compose up
```

| Service | Address |
| --- | --- |
| User UI | http://localhost:5173 |
| Admin UI | http://localhost:5174 |
| User API docs | http://localhost:5000/docs |
| Admin API docs | http://localhost:5001/docs |

The database starts empty. Open the patch loader in the admin UI, check for updates and load the current patch. The hand-entered rules are not part of this repository, so abilities can only be simulated after you enter them in the editor.

## 📚 Documentation

- [Ability system](docs/ability-system.md): how rules, buffs and formulas describe an ability
- [League mechanics](docs/league-mechanics.md): the game rules behind the simulation
- [Measuring](docs/measuring.md): how in-game measurements are done
- [Decisions](docs/decisions.md): what was built, and why that way

## 🎯 Motivation and learnings

I started this project to learn more about programming concepts, frameworks and languages, and because no existing tool for League of Legends theorycrafting did everything I wanted.

What I have learned so far:
- **Planning is essential**: many things turned out to be more complex than expected! 😅
- **Refactoring** can be quite time-consuming.
- **Dependency injection** pays off when it comes to testing.
- Hands-on experience with Docker, Vue, FastAPI and MongoDB.

## 📜 License

Copyright (C) 2023-2026 Kevin Poehlmann. The code is licensed under the [GNU Affero General Public License v3.0](LICENSE) (AGPL-3.0-only): you may use, change and share it, but if you run a modified version as a website, you must offer its users your source code. Game images and data belong to Riot Games and are not covered by it.

Liandrys2 was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games does not endorse or sponsor this project.
