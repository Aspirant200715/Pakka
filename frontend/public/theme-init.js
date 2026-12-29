// Applies the theme before first paint so there is no flash. Light by default on every device;
// a viewer's own choice from the switch is remembered.
var theme = 'light'
try {
  var t = localStorage.getItem('pakka.theme')
  if (t === 'light' || t === 'dark') theme = t
} catch {
  // storage blocked: light
}
document.documentElement.dataset.theme = theme
