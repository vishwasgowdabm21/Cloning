import React from "react";
import { AbsoluteFill, Img, interpolate, useCurrentFrame } from "remotion";

export const IllustratedMoment: React.FC<{
    src: string;
    headline?: string;
    subtext?: string;
    kicker?: string;
}> = ({ src, headline, subtext, kicker }) => {
    const frame = useCurrentFrame();
    const scale = interpolate(frame, [0, 240], [1.02, 1.1], {
        extrapolateRight: "clamp",
    });

    return (
        <AbsoluteFill style={{ backgroundColor: "#0a0a0a", overflow: "hidden" }}>
            <Img
                src={src}
                style={{
                    width: "100%",
                    height: "100%",
                    objectFit: "cover",
                    transform: `scale(${scale})`,
                    filter: "contrast(1.04) saturate(0.9)",
                }}
            />
            <AbsoluteFill
                style={{
                    background:
                        "linear-gradient(180deg, rgba(4,4,4,0.12) 0%, rgba(4,4,4,0.08) 36%, rgba(4,4,4,0.82) 100%)",
                    justifyContent: "flex-end",
                    padding: "0 72px 82px",
                }}
            >
                <div style={{ maxWidth: "54%" }}>
                    {kicker && (
                        <div
                            style={{
                                fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                                fontSize: 18,
                                letterSpacing: "0.22em",
                                textTransform: "uppercase",
                                color: "rgba(232, 213, 177, 0.9)",
                                marginBottom: 18,
                            }}
                        >
                            {kicker}
                        </div>
                    )}
                    {headline && (
                        <div
                            style={{
                                fontFamily: "'Baskerville', 'Palatino Linotype', 'Book Antiqua', Georgia, serif",
                                fontSize: 74,
                                lineHeight: 0.98,
                                color: "#F8F2E8",
                                letterSpacing: "-0.035em",
                                marginBottom: subtext ? 16 : 0,
                                textShadow: "0 10px 40px rgba(0,0,0,0.4)",
                            }}
                        >
                            {headline}
                        </div>
                    )}
                    {subtext && (
                        <div
                            style={{
                                fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                                fontSize: 28,
                                lineHeight: 1.35,
                                color: "rgba(255,255,255,0.78)",
                                maxWidth: "92%",
                            }}
                        >
                            {subtext}
                        </div>
                    )}
                </div>
            </AbsoluteFill>
        </AbsoluteFill>
    );
};
