import React from "react";
import { AbsoluteFill, useCurrentFrame, interpolate } from "remotion";

export interface BetaLectureProps {
  title: string;
  subject: string;
  chapter: string;
  bulletNotes: string[];
}

export const BetaLecture: React.FC<BetaLectureProps> = ({
  title = "Cardiac Anatomy & Coronary Supply",
  subject = "1st Year MBBS • Anatomy",
  chapter = "Thorax",
  bulletNotes = [
    "Apex beat: Left 5th intercostal space, 9 cm from midline",
    "Right atrium receives SVC, IVC & coronary sinus",
    "Left ventricle wall is ~3x thicker than right ventricle",
  ],
}) => {
  const frame = useCurrentFrame();
  const glow = interpolate(Math.sin(frame / 18), [-1, 1], [0.4, 0.9]);

  return (
    <AbsoluteFill
      style={{
        background: "linear-gradient(160deg, #060911 0%, #0b1324 100%)",
        color: "#f4f7fb",
        fontFamily: "Inter, system-ui, sans-serif",
        padding: 48,
        justifyContent: "space-between",
      }}
    >
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <div style={{ fontSize: 32, fontWeight: 800, color: "#00e5ff" }}>
          BETA <span style={{ fontSize: 16, color: "#a5b4fc", marginLeft: 12 }}>FREE FOR ALL</span>
        </div>
        <div style={{ fontSize: 20, color: "#94a3b8" }}>{subject} • {chapter}</div>
      </div>

      <div
        style={{
          border: `2px solid rgba(0, 229, 255, ${glow})`,
          boxShadow: `0 0 40px rgba(0, 229, 255, ${glow * 0.45})`,
          borderRadius: 24,
          padding: 40,
          background: "rgba(15, 23, 42, 0.72)",
        }}
      >
        <div style={{ fontSize: 44, fontWeight: 800, marginBottom: 24 }}>{title}</div>
        {bulletNotes.map((note, idx) => (
          <div key={idx} style={{ fontSize: 26, color: "#cbd5e1", marginBottom: 14 }}>
            • {note}
          </div>
        ))}
      </div>

      <div style={{ display: "flex", justifyContent: "space-between", fontSize: 18, color: "#64748b" }}>
        <span>Support: t.me/betabot_hub</span>
        <span>Owner: t.me/sukoon_s</span>
      </div>
    </AbsoluteFill>
  );
};
