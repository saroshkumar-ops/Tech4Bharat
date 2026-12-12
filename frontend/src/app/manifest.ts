import type { MetadataRoute } from "next";

export default function manifest(): MetadataRoute.Manifest {
  return {
    name: "SwarnaSetu",
    short_name: "SwarnaSetu",
    description: "Voice-first gold custody and karigar job-work trust ledger.",
    start_url: "/",
    display: "standalone",
    background_color: "#12142b",
    theme_color: "#12142b",
    icons: [
      {
        src: "/favicon.ico",
        sizes: "any",
        type: "image/x-icon",
      },
    ],
  };
}
