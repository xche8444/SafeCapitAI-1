# Motion / Remotion Map

## 1. Scope

The `motion/` directory is a separate Remotion project for generated/promotional video content.

It is not required for:

- frontend runtime
- backend runtime
- data scheduler runtime

It is an auxiliary media-production module.

## 2. Main entry files

- `motion/src/index.ts`
  - Remotion root registration entry

- `motion/src/Root.tsx`
  - composition registry

## 3. Registered compositions

Current compositions declared in `motion/src/Root.tsx`:

- `HelloWorld`
- `OnlyLogo`
- `OnlyFinance`

## 4. Composition details

### `HelloWorld`

- demo/sample composition
- 150 frames
- 30 fps
- 1920x1080

### `OnlyLogo`

- logo-focused composition
- 150 frames
- 30 fps
- 1920x1080

### `OnlyFinance`

- promotional finance/brand video
- 2640 frames
- 30 fps
- 1920x1080
- longer-form brand/promo storytelling composition

## 5. Important source files

### Core

- `motion/src/HelloWorld.tsx`
- `motion/src/OnlyFinanceVideo.tsx`
- `motion/src/OnlyFinanceAudio.tsx`

### HelloWorld assets/components

- `motion/src/HelloWorld/Arc.tsx`
- `motion/src/HelloWorld/Atom.tsx`
- `motion/src/HelloWorld/Logo.tsx`
- `motion/src/HelloWorld/Subtitle.tsx`
- `motion/src/HelloWorld/Title.tsx`
- `motion/src/HelloWorld/constants.ts`

### OnlyFinance scene breakdown

- `motion/src/OnlyFinanceScenes/Scene1Problem.tsx`
- `motion/src/OnlyFinanceScenes/Scene2Solution.tsx`
- `motion/src/OnlyFinanceScenes/Scene3Features.tsx`
- `motion/src/OnlyFinanceScenes/Scene4Personalization.tsx`
- `motion/src/OnlyFinanceScenes/Scene5UserExperience.tsx`
- `motion/src/OnlyFinanceScenes/Scene6AI.tsx`
- `motion/src/OnlyFinanceScenes/Scene7Risk.tsx`
- `motion/src/OnlyFinanceScenes/Scene8Social.tsx`
- `motion/src/OnlyFinanceScenes/Scene9CTA.tsx`

This scene structure strongly suggests `OnlyFinance` is a narrative marketing video for the platform.

## 6. Tooling

Main config files:

- `motion/package.json`
- `motion/remotion.config.ts`
- `motion/tsconfig.json`
- `motion/eslint.config.mjs`
- `motion/postcss.config.mjs`

## 7. Practical role in the repository

This module is useful for:

- promotional exports
- investor/demo videos
- product storytelling assets

It does not appear to be embedded into the main frontend bundle.

## 8. Recommended reading order

1. `motion/src/index.ts`
2. `motion/src/Root.tsx`
3. `motion/src/OnlyFinanceVideo.tsx`
4. `motion/src/OnlyFinanceScenes/*`
