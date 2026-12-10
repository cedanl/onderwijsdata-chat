// A reasoning step once its tool_end arrives. The server reads the outcome from the tool
// result (#386): status 'empty', 'error' or 'buiten_scope' (#640) with its own label; no status means it delivered.
// exportKey: the table this step left in the store, for the CSV download (#269).
// dataKey: the data this step loaded or made; saved with the conversation as its recipe, so a
// reopened conversation knows its data again without a new question (#551).
export function finishStep(step, ev) {
  const done = {
    ...step, done: true, snippet: ev.snippet || null, exportKey: ev.export_key || null, dataKey: ev.data_key || null,
  }
  if (!ev.status) return done
  return { ...done, status: ev.status, statusLabel: ev.status_label, suggesties: ev.suggesties || null }
}

// Which running step a tool_end closes (#1489). Two calls of the same tool run at once and may end in any order: the
// event carries the id of its call, and the first open step with that id is the one. A step of code repeats its id
// (`code-get_maat`) but runs one at a time, so "first open" still holds. Without an id on the event, or without an
// open step that has it (a start from before #1489), the old rule: the first open step of that name.
export function endStep(tools, ev) {
  const open = t => !t.done && t.name === ev.name
  let i = ev.id ? tools.findIndex(t => open(t) && t.id === ev.id) : -1
  if (i < 0) i = tools.findIndex(open)
  return i < 0 ? tools : tools.map((t, j) => (j === i ? finishStep(t, ev) : t))
}

// A failed or empty step that a later run of the same tool made good (#426): the app
// recovered by itself, so the card says so instead of leaving a bare "Filter mislukt".
export function markRecovered(steps) {
  return steps.map((step, i) => {
    if (!step.done || !step.status) return step
    const later = steps.slice(i + 1).some(s => s.name === step.name && s.done && !s.status)
    return later ? { ...step, recovered: true } : step
  })
}

// A stop landed while this step ran (#1087): the server does not wait for the tool, so no tool_end follows. The step
// closes as stopped instead of pulsing in a finished message.
export function stopOpenSteps(tools) {
  return (tools || []).map(step => (step.done ? step : { ...step, done: true, status: 'stopped', statusLabel: 'Gestopt' }))
}
