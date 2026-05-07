import React from "react";
import { AbsoluteFill, useCurrentFrame, interpolate, spring } from "remotion";

export const CinematicTextCard: React.FC<{
    text: string;
    subtext?: string;
    fps?: number;
}> = ({ text, subtext, fps = 30 }) => {
    const frame = useCurrentFrame();

    // Slow, terrifying scale up
    const scale = interpolate(frame, [0, 150 * fps], [1, 1.15], {
        extrapolateRight: "clamp",
    });

    // Fade in
    const opacity = interpolate(frame, [0, 30], [0, 1], {
        extrapolateRight: "clamp",
    });

    return (
        <AbsoluteFill
            style={{
                backgroundColor: "black",
                justifyContent: "center",
                alignItems: "center",
                flexDirection: "column",
                opacity,
            }}
        >
            <h1
                style={{
                    fontFamily: "'Helvetica Neue', Helvetica, sans-serif",
                    fontWeight: 800,
                    color: text.includes("%") ? "#D32F2F" : "white", // Red for stats, white for words
                    fontSize: "120px",
                    textAlign: "center",
                    margin: 0,
                    letterSpacing: "-2px",
                    transform: `scale(${scale})`,
                    textTransform: "uppercase"
                }}
            >
                {text}
            </h1>

            {subtext && (
                <h2 style={{
                    fontFamily: "'Helvetica Neue', Helvetica, sans-serif",
                    fontWeight: 400,
                    color: "#888",
                    fontSize: "40px",
                    marginTop: "20px",
                    transform: `scale(${scale})`
                }}>
                    {subtext}
                </h2>
            )}
        </AbsoluteFill>
    );
};
