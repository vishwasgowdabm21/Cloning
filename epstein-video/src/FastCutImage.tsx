import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";

export const FastCutImage: React.FC<{
    src: string;
    startFrame: number;
    durationFrames: number;
}> = ({ src, startFrame, durationFrames }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();

    // Only render if we are currently inside the active window
    const isActive = frame >= startFrame && frame <= startFrame + durationFrames;

    if (!isActive) return null;

    const localFrame = frame - startFrame;

    // Hard, fast pop-in scale
    const scale = interpolate(
        localFrame,
        [0, durationFrames],
        [1.1, 1.25],
        { extrapolateRight: "clamp" }
    );

    // Film burn / glitch opacity flash at the start and end of the cut
    const opacity = interpolate(
        localFrame,
        [0, 2, durationFrames - 2, durationFrames],
        [0.6, 1, 1, 0.4],
        { extrapolateRight: "clamp" }
    );

    // Small shake effect for intensity
    const xShake = Math.sin(localFrame * 2) * 8 * (1 - localFrame / durationFrames);
    const yShake = Math.cos(localFrame * 3) * 6 * (1 - localFrame / durationFrames);

    return (
        <AbsoluteFill style={{
            zIndex: 50,
            justifyContent: "center",
            alignItems: "center",
            backgroundColor: "black"
        }}>
            <Img
                src={staticFile(`assets/generated/${src}`)}
                style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${scale}) translate(${xShake}px, ${yShake}px)`,
                    opacity,
                    filter: "contrast(1.2) saturate(0.8)", // Gritty documentary look
                }}
            />
            {/* Edge vignette to focus the fast cut */}
            <div style={{
                position: "absolute",
                width: "100%",
                height: "100%",
                boxShadow: "inset 0 0 150px rgba(0,0,0,0.9)",
                pointerEvents: "none"
            }} />
        </AbsoluteFill>
    );
};
