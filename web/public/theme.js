// Runs before the first paint, so a saved theme never flashes the wrong colors.
try {
  const theme = localStorage.getItem('theme')
  if (theme) document.documentElement.dataset.theme = theme
} catch {
  // Storage is blocked: follow the system theme.
}
