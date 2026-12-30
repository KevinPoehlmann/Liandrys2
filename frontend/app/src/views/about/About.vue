<template>
  <article class="about">
    <h1>About Liandrys2</h1>
    <p>
      Liandrys2 is a League of Legends damage calculator that simulates the fight instead of adding up tooltips.
      Pick two champions, click a combo together, and see the damage over time.
    </p>

    <h2>🔍 What can it do?</h2>
    <ul>
      <li>Simulate damage, healing and shielding, with both champions acting on one timeline</li>
      <li>Take levels, items, runes, summoner spells and role quests into account</li>
      <li>Compare two builds, combos or patches</li>
      <li>Show how much each item adds to the fight</li>
    </ul>

    <h2>🚧 What is missing?</h2>
    <p>
      The site is still in development. How an ability, item or rune works is entered and checked by hand, and most of
      them are not done yet. "Use Unvalidated Drafts" in the header of the Combo page also allows the unchecked ones,
      so their numbers can be wrong.
    </p>

    <h2>🧪 Why?</h2>
    <p>
      This project started as a personal challenge to learn fullstack development and turned into a tool that might help
      others too.
    </p>

    <h2>🛠️ Tech stack</h2>
    <ul>
      <li>Vue and Tailwind CSS frontend</li>
      <li>FastAPI backend with a MongoDB database</li>
      <li>Game data from Data Dragon, CommunityDragon and the League of Legends Wiki</li>
      <li>Docker for deployment</li>
    </ul>

    <h2>💬 Feedback?</h2>
    <p>
      Got ideas or found a bug? Open an issue on
      <a href="https://github.com/KevinPoehlmann/Liandrys2/issues" target="_blank" rel="noopener">GitHub</a>.
    </p>

    <p class="legal">
      Liandrys2 was created under Riot Games' "Legal Jibber Jabber" policy using assets owned by Riot Games. Riot Games
      does not endorse or sponsor this project.
    </p>
  </article>
</template>

<style scoped>
.about { @apply mx-auto max-w-3xl px-4 py-8 leading-relaxed; }
h1 { @apply mb-4 text-3xl font-bold; }
h2 { @apply mb-2 mt-8 text-xl font-semibold; }
ul { @apply list-disc space-y-1 pl-6; }
a { @apply underline; }
.legal { @apply mt-10 text-sm opacity-70; }
</style>
