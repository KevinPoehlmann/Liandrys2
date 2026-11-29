import axios from 'axios'
import { inject, reactive } from 'vue'

const ENUMS = Symbol('enums')

// Filled once at startup; until the answer arrives every list is undefined, so the selects stay empty briefly.
export function provideEnums(app) {
  const enums = reactive({})
  axios.get('/enum/')
    .then(({ data }) => Object.assign(enums, data))
    .catch(error => console.error('Could not load the enums', error))
  app.provide(ENUMS, enums)
}

export const useEnums = () => inject(ENUMS)
