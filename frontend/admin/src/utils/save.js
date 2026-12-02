import axios from 'axios'
import { ref } from 'vue'

const copy = value => JSON.parse(JSON.stringify(value))

// The PUT answers {document, warnings, copied}; `copied` names the later patches the save reached. The document is what was stored (loader-made parts and validated
// recomputed by the server), so the editor continues from it instead of from what it sent.
export function useSave(url, document, original) {
  const saving = ref(false)
  const error = ref(null)
  const warnings = ref([])
  const copied = ref([])
  const saved = ref(false)

  async function save() {
    saving.value = true
    saved.value = false
    error.value = null
    warnings.value = []
    copied.value = []
    try {
      const { data } = await axios.put(url, document.value)
      document.value = copy(data.document)
      original.value = copy(data.document)
      warnings.value = data.warnings
      copied.value = data.copied
      saved.value = true
    } catch (failure) {
      error.value = describeError(failure)
    } finally {
      saving.value = false
    }
  }

  return { save, saving, saved, error, warnings, copied }
}

function describeError(failure) {
  const detail = failure.response?.data?.detail
  // FastAPI's request validation sends a list; our own HTTPExceptions send a string.
  if (Array.isArray(detail)) return detail.map(({ loc, msg }) => `${loc.join('.')}: ${msg}`).join('\n')
  return detail ?? failure.message
}
