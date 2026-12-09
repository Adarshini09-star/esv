/** Product tutorial (version 2). Set NEXT_PUBLIC_TUTORIAL_VIDEO_URL at build time to serve the 33 MB file from object storage instead of public/. */
const SRC = process.env.NEXT_PUBLIC_TUTORIAL_VIDEO_URL || '/tutorial/terrasense-tutorial-v2.mp4'

export function TutorialVideo() {
  return (
    <figure data-testid="tutorial-video">
      <video className="aspect-video w-full rounded-xl bg-page" controls preload="none" playsInline poster="/tutorial/terrasense-tutorial-v2-poster.png" aria-describedby="tutorial-caption">
        <source src={SRC} type="video/mp4" />
        <track kind="captions" src="/tutorial/terrasense-tutorial-v2.en.vtt" srcLang="en" label="English" default />
        Your browser cannot play this video. <a href={SRC}>Download it (MP4)</a>.
      </video>
      <figcaption id="tutorial-caption" className="mt-3 text-[14px] leading-6 text-ink-2">
        A 4-minute tour of TerraSense: recorded floods, stations, analytics, flood replay and the experimental 24-hour river-level model.
      </figcaption>
    </figure>
  )
}
