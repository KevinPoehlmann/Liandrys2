import { createRouter, createWebHashHistory } from "vue-router";

import About from "./views/about/About.vue";
import ComboView from "./views/combo/ComboView.vue";


const router = createRouter({
    history: createWebHashHistory(),
    routes: [
        {
            path: "/",
            name: "combo",
            component: ComboView
        },
        {
            path: "/combo",
            redirect: "/"
        },
        {
            path: "/about",
            name: "about",
            component: About,
        }
    ]
})

export default router;
