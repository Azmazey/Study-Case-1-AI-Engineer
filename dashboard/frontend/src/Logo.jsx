import { useState } from "react";

// Taruh logo asli di dashboard/frontend/public/logo-bdl.png. Kalau belum ada, dipakai logo sementara.
export function Logo({ className = "" }) {
  const [src, setSrc] = useState("/logo-bdl.png");
  return (
    <img
      className={`logo ${className}`}
      src={src}
      alt="Logo Big Data Lab"
      draggable={false}
      onError={() => src !== "/logo-fallback.svg" && setSrc("/logo-fallback.svg")}
    />
  );
}
