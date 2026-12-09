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

1. **Full screen on play.** On Android Chrome that means real fullscreen, with the house player
   and the orientation locked to landscape. **On iPhone, Apple's own fullscreen player**
   (`video.webkitEnterFullscreen()`, called inside the play tap). iPhone Safari has no element
   fullscreen, so the house player could only fill the page with Safari's bars still showing,
   and Kaza ruled the space matters more: "on mobile it really matters, you gain a lot of
   space with fullscreen." The cost, accepted: Apple's controls, and anything you draw over the
   video (narration cards) doesn't show inside it, so the transcript has to carry it.
2. **Upright → a "Turn your phone sideways" prompt**, in the house style. On iPhone too:
   opened straight away, Apple's player skipped the turn (Kaza flagged it). But Apple's
   fullscreen opens only from a tap and a turn isn't one, so on iPhone the turn swaps the
   prompt to **"Tap to play"**, and that tap opens Apple's player sideways. Already sideways at
   the first press: straight to Apple's player in one tap. The DMX version is a
   lime phone icon rocking sideways with a tracked Termina label on navy. It shows only while
   the film fills an upright screen (an `orientation: portrait` media query), hides as soon as
   the phone turns, and is a button: a tap means "I'll watch upright" and starts playback.
   Kaza: "the indication is fantastic."
3. **Hold playback until the turn.** The film must not start while the prompt is up.
4. **Closing ends it.** Leaving full screen (the X, Android's back gesture, Apple's Done or
   swipe-down) stops playback and returns to the poster. Never leave a small inline player
   running on the page behind it as a second thing to close. On iPhone that means listening for
   `webkitendfullscreen` and stopping; without it Apple's player closes onto your inline one.

## The traps

- **A rotation is not a user gesture**, and phones only allow audible playback from one. Waiting
  and calling `play()` on the turn is refused or forced silent. The tap has to *prime* the
  element: play muted, pause on the first frame once the promise resolves (that unlocks it),
  and on the turn unmute and play from 0.
- **The fallback, when neither real fullscreen nor Apple's player is available** (an older
  iPhone, a refused request), is the house player lifted to fill the screen — and
  **`position: fixed` is not enough for that.** The player sits inside page-builder wrappers,
  and any ancestor with a transform, filter or isolation traps a fixed element. On DMX it drew
  under the site header and stopped short of the screen's foot. Put it in the **top layer**:
  `popover="manual"` plus `showPopover()` (iOS 17+), with the attribute added only while open,
  because a closed popover is `display: none`.
- **Detect Apple's player by capability, not user agent:** a phone with no element
  `requestFullscreen` but a `webkitEnterFullscreen` on the video.
- **Tap-to-pause on touch goes on `pointerup`, never `click`.** iOS Safari swallows the click
  when anything changes during the tap; even the control bar fading in counted, so the first
  tap only showed the bar and pausing took two. Toggle on a touch `pointerup` that didn't move,
  ignore the click that may follow, and wake the bar on `pointermove` only for
  `pointerType === 'mouse'` (iOS fires a synthetic mousemove on every tap).
- **The prompt must sit under the close button.** If it sits over it, the X dims and taps on it
  dismiss the prompt instead of closing.

## Reference

DMX Power's theme carries a working version: `web/themes/front/js/video-player.js`
(`usesAppleFullscreen()`, `goFull()`, `immersive()`, the priming in `play()`) and
`web/themes/front/src/css/components/video-player.css` (Phones section). The house control bar
is in the same files, because native controls can't be branded (Firefox offers no styling hooks).
