import { Composition, staticFile } from "remotion";
import { VideoEssay } from "./VideoEssay";
import editMap from "./assets/audio/edit_map.json"; // We will generate this
import timestampsData from "./assets/audio/timestamps.json";
import styleMap from "./assets/edit_style.json";

const fps = 30;
const fallbackDurationInFrames = 28200;

const getDurationInFrames = () => {
    const segments = (timestampsData as { segments?: Array<{ end?: number }> }).segments ?? [];
    const lastEnd = segments.length > 0 ? Number(segments[segments.length - 1]?.end ?? 0) : 0;

    if (!Number.isFinite(lastEnd) || lastEnd <= 0) {
        return fallbackDurationInFrames;
    }

    // Give the final shot a little breathing room after the last spoken word.
    return Math.ceil((lastEnd + 1.5) * fps);
};

export const RemotionRoot: React.FC = () => {
    return (
        <>
            <Composition
                id="EpsteinPsychologyVideo"
                component={VideoEssay}
                durationInFrames={getDurationInFrames()}
                fps={fps}
                width={1920}
                height={1080}
                defaultProps={{
                    editMap: editMap,
                    styleMap: styleMap,
                    audioSrc: staticFile("assets/audio/voiceover.mp3"),
                }}
            />
        </>
    );
};
