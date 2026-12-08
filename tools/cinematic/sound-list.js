(() => {
  // Lists the address of the sound an Instagram sound page plays, then its
  // length. Run on the sound page as a page script. Before the sound has
  // loaded it says none yet: click Play, wait and run it again.
  const a = [...document.querySelectorAll('audio')]
    .find(x => /^https:\/\//.test(x.currentSrc) && isFinite(x.duration) &&
      x.duration > 0);
  if (!a) return 'none yet';
  return a.currentSrc + '\nlength ' + a.duration.toFixed(1);
})()
