---
name: video-on-phones
description: House behaviour for a video a visitor plays on a phone — full screen, a rotate prompt, hold until the turn, and closing fullscreen ends playback
metadata:
  type: feedback
---

# Video on phones: full screen, rotate prompt, hold for the turn

Kaza's rule for every build, set on DMX Power on 2026-12-07: when someone presses play on a
phone, the film opens full screen, and if the phone is upright it **asks for a turn and waits
for it**. Closing full screen ends playback.

1. **Full screen on play.** On Android Chrome that means real fullscreen with the orientation
   locked to landscape. iPhone Safari has no element fullscreen and no orientation lock for a
   page's own player, so there the player is lifted to fill the screen.
2. **Upright → a "Turn your phone sideways" prompt**, in the house style. The DMX version is a
   lime phone icon rocking sideways with a tracked Termina label on navy. It shows only while
   the film fills an upright screen (an `orientation: portrait` media query), hides as soon as
   the phone turns, and is a button: a tap means "I'll watch upright" and starts playback.
   Kaza: "the indication is fantastic."
3. **Hold playback until the turn.** The film must not start while the prompt is up.
4. **Closing ends it.** Leaving full screen (the X, Android's back gesture, exiting fullscreen)
   stops playback and returns to the poster. Never leave a small inline player running on the
   page behind it, as a second thing to close.

## The traps

- **A rotation is not a user gesture**, and phones only allow audible playback from one. Waiting
  and calling `play()` on the turn is refused or forced silent. The tap has to *prime* the
  element: play muted, pause on the first frame once the promise resolves (that unlocks it),
  and on the turn unmute and play from 0.
- **`position: fixed` is not enough on iPhone.** The player sits inside page-builder wrappers,
  and any ancestor with a transform, filter or isolation traps a fixed element. On DMX it drew
  under the site header and stopped short of the screen's foot. Put it in the **top layer**:
  `popover="manual"` plus `showPopover()` (iOS 17+), with the attribute added only while open,
  because a closed popover is `display: none`.
- **Don't hand the video to iOS's native fullscreen player** (`webkitEnterFullscreen`). That is
  what leaves your own player open behind it, and it swaps the house controls for Apple's.
- **Wake the control bar on typed pointer events, never `mousemove`/`touchstart`.** On a tap
  iOS first fires a synthetic mousemove; revealing the bar in answer reads to Safari as a
  hover-reveal, so it swallows the tap and pausing takes a double-tap. Wake on `pointermove`
  only when `pointerType === 'mouse'`, and on `pointerdown` for touch.
- **The prompt must sit under the close button.** If it sits over it, the X dims and taps on it
  dismiss the prompt instead of closing.

## Reference

DMX Power's theme carries a working version: `web/themes/front/js/video-player.js`
(`goFull()`, `immersive()`, the priming in `play()`) and
`web/themes/front/src/css/components/video-player.css` (Phones section). The house control bar
is in the same files, because native controls can't be branded (Firefox offers no styling hooks).
