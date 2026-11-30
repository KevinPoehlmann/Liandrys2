import { createRouter, createWebHashHistory } from "vue-router";

import Patchloader from "./views/patchloader/PatchLoader.vue";
import Dataoverview from "./views/dataoverview/Dataoverview.vue";
import Migration from "./views/migration/Migration.vue";
import EditorPage from "./views/editor/EditorPage.vue";

// One editor page for every type; the route names stay, so the data overview links by type.
const editorRoute = type => ({
    path: `/${type}/:id`,
    name: type,
    component: EditorPage,
    props: route => ({ type, id: route.params.id })
});

const router = createRouter({
    history: createWebHashHistory(),
    routes: [
        {
            path: "/",
            name: "patchloader",
            component: Patchloader
        },
        {
            path: "/data",
            name: "data",
            component: Dataoverview
        },
        {
            path: "/migration",
            name: "migration",
            component: Migration
        },
        ...["champion", "item", "rune", "summonerspell"].map(editorRoute),
    ]
})


export default router;