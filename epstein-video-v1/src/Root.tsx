import { Composition, staticFile, getInputProps } from "remotion";
import { VideoEssay } from "./VideoEssay";
import editMap from "./assets/audio/edit_map.json"; // We will generate this
import styleMap from "./assets/edit_style.json";

export const RemotionRoot: React.FC = () => {
    // We assume audio was 27 minutes. We will dynamically calculate frames (fps: 30)
    // Let's assume the max length of editMap dictates the duration or we pass it
    // In a real Remotion project, durationInFrames is calculated dynamically or fixed.
    // 27 mins * 60 = 1620 secs -> * 30 fps = 48600 frames

    return (
        <>
            <Composition
                id="EpsteinPsychologyVideo"
                component={VideoEssay}
                durationInFrames={48600}
                fps={30}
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
