import React from "react";
import { AbsoluteFill, useCurrentFrame, Img, interpolate } from "remotion";

export const EyeLineParallax: React.FC<{
    backgroundSrc: string;
    focusSrc: string;
    fgSrc?: string; // Background-removed subject (e.g., from rembg)
    durationInFrames: number;
    direction?: "left" | "right" | "zoom";
}> = ({ backgroundSrc, focusSrc, fgSrc = "", durationInFrames, direction = "zoom" }) => {
    const frame = useCurrentFrame();

    const bgScale = interpolate(frame, [0, durationInFrames], [1.1, 1.25], {
        extrapolateRight: "clamp",
    });

    const fgScale = direction === "zoom" ? interpolate(frame, [0, durationInFrames], [1.05, 1.15]) : 1.1;
    const fgTranslateX = direction === "left"
        ? interpolate(frame, [0, durationInFrames], [0, -50])
        : direction === "right"
            ? interpolate(frame, [0, durationInFrames], [0, 50])
            : 0;

    return (
        <AbsoluteFill
            style={{
                overflow: "hidden",
                backgroundColor: "#050505",
                display: "flex",
                justifyContent: "center",
                alignItems: "center",
            }}
        >
            <Img
                src={backgroundSrc}
                style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${bgScale})`,
                    position: "absolute",
                    opacity: 0.92,
                }}
            />
            <AbsoluteFill
                style={{
                    background:
                        "radial-gradient(circle at center, rgba(0,0,0,0.05) 0%, rgba(0,0,0,0.22) 55%, rgba(0,0,0,0.72) 100%)",
                    pointerEvents: "none",
                }}
            />

            {fgSrc ? (
                <Img
                    src={fgSrc}
                    style={{
                        height: "90%",
                        width: "auto",
                        alignSelf: "flex-end",
                        objectFit: "contain",
                        transform: `scale(${fgScale}) translateX(${fgTranslateX}px)`,
                        position: "relative",
                        zIndex: 1,
                    }}
                />
            ) : (
                <Img
                    src={focusSrc}
                    style={{
                        height: "85%",
                        width: "85%",
                        objectFit: "contain",
                        transform: `scale(${fgScale}) translateX(${fgTranslateX}px)`,
                        position: "relative",
                        zIndex: 1,
                        filter: "drop-shadow(0 20px 30px rgba(0,0,0,0.8))",
                    }}
                />
            )}
        </AbsoluteFill>
    );
};
