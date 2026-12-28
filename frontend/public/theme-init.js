// Applies the saved theme before first paint so there is no light/dark flash.
try {
  var t = localStorage.getItem('pakka.theme')
  if (t === 'light' || t === 'dark') document.documentElement.dataset.theme = t
} catch {
  // storage blocked: fall back to the device theme
}
