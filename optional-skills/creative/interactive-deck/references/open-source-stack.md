# Open-Source Stack

Versions observed in a working deck (December 2026). Check current releases before pinning.

## Runtime and build

| Package | Version | Licence | Repository |
| --- | --- | --- | --- |
| react / react-dom | 19.3.1 | MIT | github.com/facebook/react |
| vite | 8.4.5 | MIT | github.com/vitejs/vite |
| @vitejs/plugin-react | 6.4 | MIT | github.com/vitejs/vite-plugin-react |
| typescript | 7.1.2 | Apache-2.0 | github.com/microsoft/TypeScript |
| oxlint | 1.99 | MIT | github.com/oxc-project/oxc |

## Styling

| Package | Version | Licence | Repository | Role |
| --- | --- | --- | --- | --- |
| tailwindcss + @tailwindcss/vite | 4.3.5 | MIT | github.com/tailwindlabs/tailwindcss | CSS-first `@theme` tokens |
| tw-animate-css | 1.5.0 | MIT | Wombosvideo/tw-animate-css | utility animations |
| shadcn (CLI) | 4.24 | MIT | github.com/shadcn-ui/ui | component installer only; do not pull shadcn UI blocks |
| cn | 0.5.2 | MIT | github.com/shadcn-ui/cn | class merging helper |
| clsx | 2.1.1 | MIT | lukeed/clsx | dependency of `cn` |
| class-variance-authority | 0.7.1 | Apache-2.0 | github.com/joe-bell/cva | added by shadcn init, barely used |
| @base-ui/react | 1.10 | MIT | github.com/mui/base-ui | added by shadcn init, unused |
| lucide-react | 1.96 | ISC | github.com/lucide-icons/lucide | added by shadcn init, unused (icons are hand-written SVG/CSS) |

## Motion and UI kit: React Bits

- **react-bits**: github.com/DavidHDev/react-bits, docs reactbits.dev, licence **MIT + Commons
  Clause** (free for personal and commercial projects; you may not resell the components
  themselves). Components are copied into `src/components/` by the shadcn registry, not installed
  as an npm dependency, so keep the licence notice in the project.
- Transitive dependencies that arrive with the components:
  - **gsap 3.15** (github.com/greensock/GSAP; GSAP standard "no charge" licence, all plugins free
    for commercial use since 2025) with the `SplitText` and `ScrollTrigger` plugins, plus
    **@gsap/react 2.1** for `useGSAP`.
  - **motion 12.43** (github.com/motiondivision/motion, MIT) for `BlurText` and `CountUp`.
  - **Aurora** in the current release renders its own WebGL canvas and does **not** need `ogl`;
    don't add it from older docs.
  - `ShinyText`, `GradientText`, `SpotlightCard`, `TiltedCard` are self-contained (rAF / CSS).

## Fonts (CDN, not npm)

| Family | Licence | Source |
| --- | --- | --- |
| Instrument Serif | SIL OFL 1.1 | Google Fonts |
| Noto Serif SC / Noto Sans SC (Source Han) | SIL OFL 1.1 | google/fonts, github.com/adobe-fonts/source-han-serif / source-han-sans |
| Space Grotesk | SIL OFL 1.1 | github.com/floriankarsten/space-grotesk |
| JetBrains Mono | SIL OFL 1.1 | github.com/JetBrains/JetBrainsMono |
| LXGW WenKai | SIL OFL 1.1 | github.com/lxgw/LxgwWenKai |
| ZCOOL QingKe HuangYou / XiaoWei / KuaiLe | SIL OFL 1.1 | Google Fonts, zcool.com.cn |
| MiSans | Xiaomi free-commercial font licence | hyperos.mi.com/font |

## Tooling (not bundled)

- Python **Playwright** (github.com/microsoft/playwright, Apache-2.0) and **Pillow** (HPND) for
  `scripts/shoot_deck.py` and `scripts/contact_sheet.py`.
- **Netlify CLI** (github.com/netlify/cli, MIT) or any static host.

## Install path from scratch

```bash
npx create-vite@latest <dir> --template react-ts --no-interactive
cd <dir> && npm install
npm install -D tailwindcss @tailwindcss/vite
# vite.config.ts: plugins: [react(), tailwindcss()], resolve alias '@' -> src, base './'
npx shadcn@latest init
# components.json: "registries": { "@react-bits": "https://reactbits.dev/r/{name}.json" }
npx shadcn@latest add @react-bits/Aurora-TS-TW @react-bits/SplitText-TS-TW @react-bits/BlurText-TS-TW @react-bits/ShinyText-TS-TW @react-bits/CountUp-TS-TW @react-bits/AnimatedContent-TS-TW
```

Compliance notes: keep the React Bits MIT + Commons Clause notice, treat GSAP as
free-of-charge but not OSI-licensed, keep OFL notices, and note that MiSans asks for attribution
inside the software.
