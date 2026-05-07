import React from "react";
import { useCurrentFrame, useVideoConfig } from "remotion";
import timestampsData from "./assets/audio/timestamps.json";

type PreparedWord = {
    text: string;
    startFrame: number;
    endFrame: number;
};

type PreparedSegment = {
    startFrame: number;
    endFrame: number;
    text: string;
    words: PreparedWord[];
};

const prepareSegments = (fps: number): PreparedSegment[] => {
    return (timestampsData.segments ?? []).map((segment: any) => ({
        startFrame: Math.round(Number(segment.start ?? 0) * fps),
        endFrame: Math.round(Number(segment.end ?? 0) * fps),
        text: String(segment.text ?? "").trim(),
        words: Array.isArray(segment.words)
            ? segment.words.map((word: any) => ({
                text: String(word.text ?? "").trim(),
                startFrame: Math.round(Number(word.start ?? segment.start ?? 0) * fps),
                endFrame: Math.round(Number(word.end ?? segment.end ?? 0) * fps),
            }))
            : [],
    }));
};

const findActiveSegment = (
    segments: PreparedSegment[],
    frame: number,
    holdFrames: number,
): PreparedSegment | null => {
    let low = 0;
    let high = segments.length - 1;

    while (low <= high) {
        const mid = Math.floor((low + high) / 2);
        const segment = segments[mid];

        if (frame < segment.startFrame) {
            high = mid - 1;
            continue;
        }

        if (frame > segment.endFrame + holdFrames) {
            low = mid + 1;
            continue;
        }

        return segment;
    }

    return null;
};

export const Subtitles: React.FC = () => {
    const { fps } = useVideoConfig();
    const frame = useCurrentFrame();
    const holdFrames = Math.round(fps * 0.5);
    const preparedSegments = React.useMemo(() => prepareSegments(fps), [fps]);
    const activeSegment = findActiveSegment(preparedSegments, frame, holdFrames);

    if (!activeSegment) {
        return null;
    }

    return (
        <div style={{
            position: "absolute",
            bottom: "12%",
            width: "100%",
            display: "flex",
            justifyContent: "center",
            alignItems: "center",
            pointerEvents: "none",
            zIndex: 100,
        }}>
            {activeSegment.words.length === 0 && activeSegment.text ? (
                <div style={{
                    maxWidth: "58%",
                    textAlign: "center",
                    fontFamily: "'Baskerville', 'Palatino Linotype', 'Book Antiqua', Georgia, serif",
                    fontWeight: 500,
                    fontSize: "42px",
                    fontStyle: "normal",
                    color: "#FFFFFF",
                    textShadow: "0 0 20px rgba(0,0,0,0.95), 0 4px 12px rgba(0,0,0,0.8)",
                    letterSpacing: "0.2px",
                    lineHeight: 1.28,
                }}>
                    {activeSegment.text}
                </div>
            ) : (
                <div style={{
                    display: "flex",
                    flexWrap: "wrap",
                    justifyContent: "center",
                    maxWidth: "60%",
                    textAlign: "center",
                    gap: "4px 2px",
                }}>
                    {activeSegment.words.map((word, wordIndex) => {
                        const isWordActive = frame >= word.startFrame && frame <= word.endFrame + 2;
                        const isPastWord = frame > word.endFrame + 2;

                        const color = isWordActive
                            ? "#F9A825"
                            : isPastWord
                                ? "#FFFFFF"
                                : "rgba(255, 255, 255, 0.4)";

                        const scale = isWordActive ? 1.08 : 1.0;
                        const textShadow = isWordActive
                            ? "0 0 24px rgba(249, 168, 37, 0.6), 0 4px 12px rgba(0,0,0,0.8)"
                            : "0 4px 12px rgba(0,0,0,0.8)";
                        const translateY = isWordActive ? -4 : 0;

                        return (
                            <span
                                key={wordIndex}
                                style={{
                                    margin: "0 6px",
                                    fontFamily: "'Baskerville', 'Palatino Linotype', 'Book Antiqua', Georgia, serif",
                                    fontWeight: 600,
                                    fontSize: "44px",
                                    fontStyle: "normal",
                                    color,
                                    transform: `scale(${scale}) translateY(${translateY}px)`,
                                    textShadow,
                                    display: "inline-block",
                                    letterSpacing: "0.2px",
                                    lineHeight: 1.25,
                                }}
                            >
                                {word.text}
                            </span>
                        );
                    })}
                </div>
            )}
        </div>
    );
};
