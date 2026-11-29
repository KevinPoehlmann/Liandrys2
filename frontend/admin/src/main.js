import { createApp } from 'vue'
import './style.css'
import router from "./routes";
import App from './App.vue'
import { provideEnums } from './utils/enums'


const app = createApp(App)
app.use(router)
provideEnums(app)
app.mount('#app')
