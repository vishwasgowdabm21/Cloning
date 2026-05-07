import React from "react";
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const QuoteCard: React.FC<{
    quote: string;
    source: string;
    context?: string;
    label?: string;
}> = ({ quote, source, context, label = "Documented Statement" }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const enter = spring({
        fps,
        frame,
        config: { damping: 20, stiffness: 120 },
    });

    return (
        <AbsoluteFill
            style={{
                justifyContent: "center",
                alignItems: "center",
                background:
                    "linear-gradient(180deg, rgba(11,11,11,0.98) 0%, rgba(20,16,14,1) 100%)",
            }}
        >
            <div
                style={{
                    width: "72%",
                    maxWidth: 1280,
                    padding: "54px 64px 58px",
                    borderRadius: 28,
                    border: "1px solid rgba(247,240,224,0.12)",
                    background:
                        "linear-gradient(180deg, rgba(33,27,24,0.92) 0%, rgba(12,10,9,0.98) 100%)",
                    boxShadow: "0 36px 110px rgba(0,0,0,0.48)",
                    transform: `translateY(${22 - (enter * 22)}px) scale(${0.97 + (enter * 0.03)})`,
                }}
            >
                <div
                    style={{
                        fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                        fontSize: 18,
                        letterSpacing: "0.24em",
                        textTransform: "uppercase",
                        color: "rgba(232, 213, 177, 0.82)",
                        marginBottom: 20,
                    }}
                >
                    {label}
                </div>
                <div
                    style={{
                        fontFamily: "'Baskerville', 'Palatino Linotype', 'Book Antiqua', Georgia, serif",
                        fontSize: 72,
                        lineHeight: 1.02,
                        color: "#F7F0E0",
                        letterSpacing: "-0.035em",
                    }}
                >
                    “{quote}”
                </div>
                <div
                    style={{
                        width: 180,
                        height: 2,
                        background: "rgba(232, 213, 177, 0.38)",
                        marginTop: 34,
                        marginBottom: 24,
                    }}
                />
                <div
                    style={{
                        fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                        fontSize: 28,
                        letterSpacing: "0.08em",
                        textTransform: "uppercase",
                        color: "#F0B04F",
                    }}
                >
                    {source}
                </div>
                {context && (
                    <div
                        style={{
                            marginTop: 14,
                            fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                            fontSize: 24,
                            lineHeight: 1.35,
                            color: "rgba(255,255,255,0.68)",
                            maxWidth: "90%",
                        }}
                    >
                        {context}
                    </div>
                )}
            </div>
        </AbsoluteFill>
    );
};
