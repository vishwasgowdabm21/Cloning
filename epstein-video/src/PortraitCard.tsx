import React from "react";
import { AbsoluteFill, Img, spring, useCurrentFrame, useVideoConfig } from "remotion";

const formatYears = (years?: string): string => {
    const trimmed = years?.trim();
    if (!trimmed) {
        return "";
    }
    const livingMatch = trimmed.match(/^(\d{4})\s*-\s*$/);
    if (livingMatch) {
        return `b. ${livingMatch[1]}`;
    }
    return trimmed;
};

export const PortraitCard: React.FC<{
    src: string;
    name: string;
    detail?: string;
    years?: string;
    label?: string;
}> = ({ src, name, detail, years, label = "Contextual Figure" }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();
    const yearsLabel = formatYears(years);
    const enter = spring({
        fps,
        frame,
        config: { damping: 18, stiffness: 110 },
    });

    return (
        <AbsoluteFill
            style={{
                justifyContent: "center",
                alignItems: "center",
                background:
                    "radial-gradient(circle at top, rgba(38,38,38,0.28) 0%, rgba(12,12,12,0.98) 62%, #060606 100%)",
            }}
        >
            <div
                style={{
                    width: "66%",
                    maxWidth: 1180,
                    padding: "48px 56px 52px",
                    borderRadius: 28,
                    background: "linear-gradient(180deg, rgba(27,27,27,0.96) 0%, rgba(9,9,9,0.98) 100%)",
                    boxShadow: "0 40px 120px rgba(0,0,0,0.45)",
                    border: "1px solid rgba(255,255,255,0.08)",
                    transform: `translateY(${18 - (enter * 18)}px) scale(${0.96 + (enter * 0.04)})`,
                    opacity: 0.84 + (enter * 0.16),
                }}
            >
                <div
                    style={{
                        fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                        fontSize: 18,
                        letterSpacing: "0.24em",
                        textTransform: "uppercase",
                        color: "rgba(232, 213, 177, 0.78)",
                        marginBottom: 22,
                    }}
                >
                    {label}
                </div>
                <div
                    style={{
                        display: "grid",
                        gridTemplateColumns: "360px 1fr",
                        gap: 42,
                        alignItems: "center",
                    }}
                >
                    <div
                        style={{
                            background: "rgba(0,0,0,0.34)",
                            borderRadius: 24,
                            padding: 16,
                            border: "1px solid rgba(255,255,255,0.08)",
                        }}
                    >
                        <Img
                            src={src}
                            style={{
                                width: "100%",
                                aspectRatio: "4 / 5",
                                objectFit: "cover",
                                borderRadius: 18,
                                filter: "grayscale(0.08) contrast(1.05)",
                                boxShadow: "0 22px 40px rgba(0,0,0,0.45)",
                            }}
                        />
                    </div>
                    <div style={{ display: "flex", flexDirection: "column", gap: 14 }}>
                        <div
                            style={{
                                fontFamily: "'Baskerville', 'Palatino Linotype', 'Book Antiqua', Georgia, serif",
                                fontSize: 78,
                                lineHeight: 0.95,
                                color: "#F7F0E0",
                                letterSpacing: "-0.04em",
                            }}
                        >
                            {name}
                        </div>
                        {(detail || yearsLabel) && (
                            <div
                                style={{
                                    fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                                    fontSize: 26,
                                    letterSpacing: "0.1em",
                                    textTransform: "uppercase",
                                    color: "rgba(255,255,255,0.68)",
                                }}
                            >
                                {[detail, yearsLabel].filter(Boolean).join(" • ")}
                            </div>
                        )}
                    </div>
                </div>
            </div>
        </AbsoluteFill>
    );
};
