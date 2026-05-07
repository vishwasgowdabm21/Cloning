import React from "react";
import { AbsoluteFill, Sequence, Audio, useVideoConfig, staticFile } from "remotion";
import { CinematicTextCard } from "./CinematicTextCard";
import { EyeLineParallax } from "./EyeLineParallax";

export const VideoEssay: React.FC<{
    editMap: any[];
    styleMap: any;
    audioSrc: string;
}> = ({ editMap, styleMap, audioSrc }) => {
    const { fps, durationInFrames } = useVideoConfig();

    // Helper to convert timestamp (sec) to frames
    const timeToFrames = (sec: number) => Math.round(sec * fps);

    return (
        <AbsoluteFill style={{ backgroundColor: styleMap.global_settings.background_color }}>
            <Audio src={audioSrc} />

            {/* Map visual events iteratively from cue points */}
            {editMap.map((cue, index) => {
                const startFrame = timeToFrames(cue.timestamp_sec);

                // Calculate sequence duration (distance to the next cue, or end of video)
                const nextCue = editMap[index + 1];
                const endFrame = nextCue
                    ? timeToFrames(nextCue.timestamp_sec)
                    : durationInFrames;

                const durationFrames = Math.max(endFrame - startFrame, 30); // At least 1 second

                return (
                    <Sequence key={index} from={startFrame} durationInFrames={durationFrames}>
                        {cue.type === "TextCard" && (
                            <CinematicTextCard
                                text={cue.props.text}
                                subtext={cue.props.subtext}
                            />
                        )}

                        {cue.type === "Parallax" && (
                            <EyeLineParallax
                                bgSrc={staticFile(`assets/ambient/${cue.props.bg}`)}
                                fgSrc={staticFile(`assets/cutouts/${cue.props.fg || cue.props.fg1}`)}
                                durationInFrames={durationFrames}
                            />
                        )}

                        {cue.type === "Image" && (
                            <EyeLineParallax
                                bgSrc={staticFile(`assets/generated/${cue.props.src}`)}
                                fgSrc={""} /* Static no-foreground fallback */
                                durationInFrames={durationFrames}
                                direction="zoom"
                            />
                        )}

                        {cue.type === "RedditDocument" && (
                            <EyeLineParallax
                                bgSrc={staticFile(`assets/reddit/${cue.props.src}`)}
                                fgSrc={""}
                                durationInFrames={durationFrames}
                                direction="zoom"
                            />
                        )}
                    </Sequence>
                );
            })}
        </AbsoluteFill>
    );
};
