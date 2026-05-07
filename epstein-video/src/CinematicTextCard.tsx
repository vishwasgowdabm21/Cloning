import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const CinematicTextCard: React.FC<{
    text: string;
    subtext?: string;
}> = ({ text, subtext }) => {
    const { fps } = useVideoConfig();
    const frame = useCurrentFrame();

    const charsToShow = Math.floor(
        interpolate(frame, [0, 18], [0, text.length], {
            extrapolateRight: "clamp",
        })
    );
    const displayedText = text.substring(0, charsToShow);

    const subEnter = spring({
        fps,
        frame: frame - 20,
        config: { damping: 14, stiffness: 80 }
    });

    let subCharsToShow = 0;
    if (subtext) {
        subCharsToShow = Math.floor(
            interpolate(frame, [20, 40], [0, subtext.length], {
                extrapolateLeft: "clamp",
                extrapolateRight: "clamp",
            })
        );
    }
    const displayedSubtext = subtext ? subtext.substring(0, subCharsToShow) : "";

    const scale = spring({ fps, frame, config: { damping: 12, stiffness: 100 } });

    return (
        <AbsoluteFill
            style={{
                background:
                    "radial-gradient(circle at top, rgba(46,34,30,0.18) 0%, rgba(9,9,9,0.98) 58%, #050505 100%)",
                justifyContent: "center",
                alignItems: "center",
                flexDirection: "column",
            }}
        >
            <div
                style={{
                    fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                    fontWeight: 500,
                    color: "rgba(232, 213, 177, 0.84)",
                    fontSize: "18px",
                    textAlign: "center",
                    marginBottom: "20px",
                    letterSpacing: "0.24em",
                    textTransform: "uppercase",
                }}
            >
                Editorial Marker
            </div>
            <h1
                style={{
                    fontFamily: "'Baskerville', 'Palatino Linotype', 'Book Antiqua', Georgia, serif",
                    fontWeight: 600,
                    color: "#F8F2E8",
                    fontSize: "102px",
                    textAlign: "center",
                    margin: 0,
                    letterSpacing: "-0.04em",
                    textTransform: "none",
                    width: "74%",
                    lineHeight: 0.95,
                    transform: `scale(${0.9 + scale * 0.1})`,
                    opacity: 0.9 + scale * 0.1,
                    textShadow: "0 12px 36px rgba(0,0,0,0.4)",
                }}
            >
                {displayedText}
            </h1>

            {subtext && (
                <h2
                    style={{
                        fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                        fontWeight: 500,
                        color: "rgba(240, 176, 79, 0.96)",
                        fontSize: "28px",
                        marginTop: "24px",
                        width: "54%",
                        textAlign: "center",
                        opacity: subEnter,
                        transform: `translateY(${20 - subEnter * 20}px)`,
                        letterSpacing: "0.1em",
                        textTransform: "uppercase",
                        lineHeight: 1.35,
                    }}
                >
                    {displayedSubtext}
                </h2>
            )}
        </AbsoluteFill>
    );
};
