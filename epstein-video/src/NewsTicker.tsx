import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const NewsTicker: React.FC<{
    headline: string;
    subheadline: string;
    startFrame: number;
    durationFrames: number;
}> = ({ headline, subheadline, startFrame, durationFrames }) => {
    const frame = useCurrentFrame();
    const { fps } = useVideoConfig();

    const localFrame = frame - startFrame;
    const isActive = localFrame >= 0 && localFrame <= durationFrames;

    if (!isActive) return null;

    const headlineChars = Math.floor(
        interpolate(localFrame, [0, 20], [0, headline.length], { extrapolateRight: "clamp" })
    );
    const subChars = Math.floor(
        interpolate(localFrame, [15, 40], [0, subheadline.length], { extrapolateLeft: 'clamp', extrapolateRight: "clamp" })
    );

    const displayedHeadline = headline.substring(0, headlineChars);
    const displayedSubheadline = subheadline.substring(0, subChars);

    const slideIn = spring({ fps, frame: localFrame, config: { damping: 14, stiffness: 100 } });

    return (
        <AbsoluteFill style={{
            zIndex: 60,
            justifyContent: "flex-start",
            alignItems: "flex-start",
            pointerEvents: "none",
            padding: "5% 0 0 0",
        }}>
            <div style={{
                display: "flex",
                flexDirection: "column",
                width: "100%",
                transform: `translateX(${-100 + slideIn * 100}%)`,
            }}>
                <div style={{
                    backgroundColor: "#C62828",
                    color: "white",
                    padding: "12px 48px",
                    fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                    fontWeight: 700,
                    fontSize: "24px",
                    letterSpacing: "3px",
                    textTransform: "uppercase",
                    display: "inline-flex",
                    alignItems: "center",
                    boxShadow: "0 4px 20px rgba(0,0,0,0.4)",
                }}>
                    <span style={{
                        width: "10px",
                        height: "10px",
                        backgroundColor: "white",
                        borderRadius: "50%",
                        marginRight: "12px",
                        animation: "pulse 1s infinite",
                    }} />
                    Live
                </div>
                <div style={{
                    backgroundColor: "#D32F2F",
                    color: "white",
                    padding: "24px 48px",
                    fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                    fontWeight: 800,
                    fontSize: "72px",
                    letterSpacing: "-1px",
                    textTransform: "uppercase",
                    display: "inline-block",
                    boxShadow: "0 10px 30px rgba(0,0,0,0.5)",
                }}>
                    {displayedHeadline}
                    {localFrame < 25 && headlineChars < headline.length && (
                        <span style={{ marginLeft: "4px", opacity: 0.8 }}>_</span>
                    )}
                </div>
                {subheadline && (
                    <div style={{
                        backgroundColor: "#1A1A1A",
                        color: "#F5F5F5",
                        padding: "18px 48px",
                        fontFamily: "'Helvetica Neue', Helvetica, Arial, sans-serif",
                        fontWeight: 500,
                        fontSize: "32px",
                        letterSpacing: "0.5px",
                        display: "inline-block",
                        borderLeft: "12px solid #D32F2F",
                        boxShadow: "0 10px 30px rgba(0,0,0,0.5)"
                    }}>
                        {displayedSubheadline}
                    </div>
                )}
            </div>
        </AbsoluteFill>
    );
};
