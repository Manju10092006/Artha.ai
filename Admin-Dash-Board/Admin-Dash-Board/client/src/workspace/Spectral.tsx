// A ruled optical surface. The ridge density and phase follow the active schema.
import { memo } from "react";
import { Profile } from "./api";
export const Spectral = memo(function Spectral({
  profile,
}: {
  profile: Profile;
}) {
  const n = profile.columns.length;
  const phase = profile.columns.filter((c) => c.role === "measure").length / n;
  const height = 35 + phase * 49;
  return (
    <svg
      className="optics"
      viewBox="0 0 400 151"
      aria-hidden="true"
      preserveAspectRatio="none"
    >
      <defs>
        <linearGradient id="spectrum" x1="0" x2="1" y1="0.3" y2="0.6">
          {[
            "#f3f2fa",
            "#a9accc",
            "#f9faff",
            "#957bbd",
            "#ebe3fa",
            "#bccadd",
            "#fbfaff",
            "#9a91ac",
            "#e2d8f1",
          ].map((c, i) => (
            <stop key={i} offset={i / 8} stopColor={c} />
          ))}
        </linearGradient>
        <linearGradient id="foil" x2="0.2" y2="1">
          <stop stopColor="#ffffff" />
          <stop offset=".32" stopColor="#898599" />
          <stop offset=".65" stopColor="#fafbff" />
          <stop offset="1" stopColor="#a09da9" />
        </linearGradient>
      </defs>
      {Array.from({ length: 65 }, (_, i) => {
        const t = i / 64;
        const d =
          "M-12 " +
          (108 - 75 * t) +
          " C60 " +
          (82 - 147 * t) +
          " 90 " +
          (-15 + 177 * t) +
          " 187 " +
          (36 + 77 * t) +
          " S287 " +
          (171 - height * t * 2.85) +
          " 412 " +
          (36 + 29 * t);
        return (
          <path
            key={i}
            d={d}
            stroke={i % 4 === 0 ? "url(#foil)" : "url(#spectrum)"}
            strokeWidth={i % 4 === 0 ? 1 : 1.7}
            fill="none"
          />
        );
      })}
      {Array.from({ length: Math.min(n, 40) }, (_, i) => (
        <path
          key={i}
          stroke="#858095"
          d={"M" + (14 + i * 9) + " 143v" + (i % 5 === 0 ? -9 : -4)}
        />
      ))}
      <path d="M373 137h12m-6 -6v12M14 15h12m-6 -6v12" stroke="#777288" />
    </svg>
  );
});
