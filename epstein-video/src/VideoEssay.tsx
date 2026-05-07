import React from "react";
import { AbsoluteFill, Sequence, Audio, useVideoConfig, staticFile } from "remotion";
import { CinematicTextCard } from "./CinematicTextCard";
import { EyeLineParallax } from "./EyeLineParallax";
import { FastCutImage } from "./FastCutImage";
import { IllustratedMoment } from "./IllustratedMoment";
import { PortraitCard } from "./PortraitCard";
import { QuoteCard } from "./QuoteCard";
import { Subtitles } from "./Subtitles";
import aiDecisions from "./assets/audio/ai_director_decisions.json";
import optimizedAssets from "./assets/render_optimized_manifest.json";

const ORIGINAL_ASSET_DIRS: Record<string, string> = {
    Image: "assets/generated",
    ContextImage: "assets/contextual",
    RedditDocument: "assets/reddit",
};
const ASSET_TYPE_DIRS: Record<string, string> = {
    generated: "assets/generated",
    contextual: "assets/contextual",
    reddit: "assets/reddit",
};

const optimizationManifest = optimizedAssets as Record<string, {
    focus?: string;
    background?: string;
}>;

const resolveCueAssetSrc = (assetType: string | undefined, src: string): string => {
    const dir = ASSET_TYPE_DIRS[assetType ?? ""] ?? ASSET_TYPE_DIRS.generated;
    return staticFile(`${dir}/${src}`);
};

export const VideoEssay: React.FC<{
    editMap: any[];
    styleMap: any;
    audioSrc: string;
}> = ({ editMap, styleMap, audioSrc }) => {
    const { fps, durationInFrames } = useVideoConfig();

    const timeToFrames = (sec: number) => Math.round(sec * fps);
    const normalizedEditMap = React.useMemo(
        () =>
            [...(editMap ?? [])]
                .filter((cue) => cue && typeof cue.timestamp_sec === "number")
                .sort((a, b) => a.timestamp_sec - b.timestamp_sec)
                .map((cue, index) =>
                    index === 0
                        ? { ...cue, timestamp_sec: 0 }
                        : cue
                ),
        [editMap],
    );

    const preparedCues = React.useMemo(
        () =>
            normalizedEditMap.map((cue, index) => {
                const startFrame = timeToFrames(cue.timestamp_sec);
                const nextCue = normalizedEditMap[index + 1];
                const endFrame = nextCue
                    ? timeToFrames(nextCue.timestamp_sec)
                    : durationInFrames;
                const durationFrames = Math.max(endFrame - startFrame, 30);
                const src = String(cue?.props?.src ?? "");
                const cueKey = src ? `${cue.type}:${src}` : "";
                const optimizedEntry = cueKey ? optimizationManifest[cueKey] : undefined;
                const fallbackDir = ORIGINAL_ASSET_DIRS[cue.type];
                const focusSrc = optimizedEntry?.focus
                    ? staticFile(optimizedEntry.focus)
                    : fallbackDir && src
                        ? staticFile(`${fallbackDir}/${src}`)
                        : "";
                const backgroundSrc = optimizedEntry?.background
                    ? staticFile(optimizedEntry.background)
                    : focusSrc;

                return {
                    cue,
                    index,
                    startFrame,
                    durationFrames,
                    focusSrc,
                    backgroundSrc,
                };
            }),
        [durationInFrames, normalizedEditMap, fps],
    );

    return (
        <AbsoluteFill style={{ backgroundColor: styleMap.global_settings?.background_color ?? "#050505" }}>
            <Audio src={audioSrc} />

            {preparedCues.map(({ cue, index, startFrame, durationFrames, focusSrc, backgroundSrc }) => {
                return (
                    <Sequence key={index} from={startFrame} durationInFrames={durationFrames}>
                        {cue.type === "TextCard" && (
                            <CinematicTextCard
                                text={cue.props.text}
                                subtext={cue.props.subtext}
                            />
                        )}

                        {cue.type === "Parallax" && (
                            <EyeLineParallax
                                backgroundSrc={staticFile(`assets/ambient/${cue.props.bg}`)}
                                focusSrc={staticFile(`assets/ambient/${cue.props.bg}`)}
                                fgSrc={staticFile(`assets/cutouts/${cue.props.fg || cue.props.fg1}`)}
                                durationInFrames={durationFrames}
                            />
                        )}

                        {cue.type === "Image" && focusSrc && (
                            cue.props?.headline || cue.props?.subtext || cue.props?.kicker ? (
                                <IllustratedMoment
                                    src={focusSrc}
                                    kicker={cue.props?.kicker}
                                    headline={cue.props?.headline}
                                    subtext={cue.props?.subtext}
                                />
                            ) : (
                                <EyeLineParallax
                                    backgroundSrc={backgroundSrc}
                                    focusSrc={focusSrc}
                                    durationInFrames={durationFrames}
                                    direction="zoom"
                                />
                            )
                        )}

                        {cue.type === "ContextImage" && focusSrc && (
                            <EyeLineParallax
                                backgroundSrc={backgroundSrc}
                                focusSrc={focusSrc}
                                durationInFrames={durationFrames}
                                direction="zoom"
                            />
                        )}

                        {cue.type === "RedditDocument" && focusSrc && (
                            <EyeLineParallax
                                backgroundSrc={backgroundSrc}
                                focusSrc={focusSrc}
                                durationInFrames={durationFrames}
                                direction="zoom"
                            />
                        )}

                        {cue.type === "PortraitCard" && cue.props?.src && (
                            <PortraitCard
                                src={resolveCueAssetSrc(cue.props?.assetType, cue.props?.src)}
                                name={cue.props?.name}
                                detail={cue.props?.detail}
                                years={cue.props?.years}
                                label={cue.props?.label}
                            />
                        )}

                        {cue.type === "QuoteCard" && (
                            <QuoteCard
                                quote={cue.props?.quote}
                                source={cue.props?.source}
                                context={cue.props?.context}
                                label={cue.props?.label}
                            />
                        )}
                    </Sequence>
                );
            })}

            {(aiDecisions.fast_cuts ?? []).map((cut: any, idx: number) => {
                const startFrame = timeToFrames(cut.timestamp_sec);
                const durationFrames = timeToFrames(cut.duration_sec);
                return (
                    <FastCutImage
                        key={`fastcut-${idx}`}
                        src={`vips/${cut.image_src}`}
                        startFrame={startFrame}
                        durationFrames={durationFrames}
                    />
                );
            })}

            <Subtitles />
        </AbsoluteFill>
    );
};
