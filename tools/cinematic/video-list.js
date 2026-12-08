(() => {
  // Lists the video addresses of the reel this page shows: the sharpest
  // picture and the sound, one per line, then the reel's length. Pages
  // load other posts' videos too, so only the video as long as the one on
  // screen is kept. Run on the reel's own page as a page script.
  const urls = [...new Set(performance.getEntriesByType('resource')
    .map(e => e.name).filter(n => n.includes('.mp4?'))
    .map(n => n.replace(/&bytestart=\d+&byteend=\d+/, '')))];
  const seen = v => {
    const r = v.getBoundingClientRect();
    return Math.max(0, Math.min(r.right, innerWidth) - Math.max(r.left, 0)) *
      Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
  };
  const shown = [...document.querySelectorAll('video')]
    .filter(v => isFinite(v.duration) && v.duration > 0 && seen(v) > 0)
    .sort((a, b) => seen(b) - seen(a))[0];
  if (!urls.length || !shown) return 'none yet';
  const len = shown.duration;
  const tag = n => {
    try { return JSON.parse(atob(new URL(n).searchParams.get('efg'))) || {}; }
    catch (e) { return {}; }
  };
  // Instagram rounds the length down to whole seconds.
  const fits = t => len - t.duration_s > -0.5 && len - t.duration_s < 1.5;
  const ids = [...new Set(urls.map(n => tag(n))
    .filter(t => t.xpv_asset_id && fits(t))
    .map(t => String(t.xpv_asset_id)))];
  if (ids.length > 1) return 'AMBIGUOUS';
  const mine = ids.length
    ? urls.filter(n => String(tag(n).xpv_asset_id) === ids[0])
    : urls.filter(n => !tag(n).xpv_asset_id);
  if (!mine.length) return 'none yet';
  const tagged = mine.every(n => typeof tag(n).vencode_tag === 'string');
  const best = sound => mine
    .filter(n => tag(n).vencode_tag.includes('audio') === sound)
    .sort((a, b) => (tag(b).bitrate || 0) - (tag(a).bitrate || 0))[0];
  const pic = tagged && best(false), snd = tagged && best(true);
  return (pic && snd ? [pic, snd] : mine)
    .map(n => n.replace(/&efg=[^&]*/, ''))
    .concat('length ' + len.toFixed(1)).join('\n');
})()
