import React from "react";
import { AbsoluteFill, useCurrentFrame, Img, interpolate } from "remotion";

export const EyeLineParallax: React.FC<{
    bgSrc: string;
    fgSrc: string; // Background-removed subject (e.g., from rembg)
    durationInFrames: number;
    direction?: "left" | "right" | "zoom";
}> = ({ bgSrc, fgSrc, durationInFrames, direction = "zoom" }) => {
    const frame = useCurrentFrame();

    // The background slowly pushes in
    const bgScale = interpolate(frame, [0, durationInFrames], [1.1, 1.25], {
        extrapolateRight: "clamp",
    });

    // The foreground subject moves slightly differently based on direction to create 3D separation
    const fgScale = direction === "zoom" ? interpolate(frame, [0, durationInFrames], [1.05, 1.15]) : 1.1;
    const fgTranslateX = direction === "left"
        ? interpolate(frame, [0, durationInFrames], [0, -50])
        : direction === "right"
            ? interpolate(frame, [0, durationInFrames], [0, 50])
            : 0;

    return (
        <AbsoluteFill style={{ overflow: "hidden", backgroundColor: '#050505' }}>

            {/* Background Plate: Out of focus softly, scales in */}
            <Img
                src={bgSrc}
                style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    filter: "blur(8px) brightness(0.7)",
                    transform: `scale(${bgScale})`,
                    position: "absolute",
                }}
            />

            {/* Foreground Cutout: Sharp, moves differently */}
            {fgSrc && (
                <Img
                    src={fgSrc}
                    style={{
                        height: "90%",
                        width: "auto",
                        alignSelf: "center",
                        marginTop: "auto",
                        objectFit: "contain",
                        transform: `scale(${fgScale}) translateX(${fgTranslateX}px)`,
                        position: "absolute",
                        bottom: 0,
                    }}
                />
            )}
        </AbsoluteFill>
    );
};
