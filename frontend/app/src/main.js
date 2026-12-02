import { createApp } from 'vue'
import './index.css'
import router from './routes'
import App from './App.vue'
import { reportError } from './utils/errors'

const app = createApp(App)
// The last net: everything no component catches itself, incl. async hooks and watchers, lands in the error bar.
app.config.errorHandler = (error, _instance, info) => {
  console.error(error)
  reportError(error, `render the page (${info})`)
}
window.addEventListener('unhandledrejection', event => reportError(event.reason))
app.use(router)
app.mount('#app')
