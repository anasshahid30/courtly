export interface LevelCurriculumEntry {
  title: string;
  focus: string;
}

export const LEVEL_CURRICULUM: Readonly<Record<number, LevelCurriculumEntry>>;

export function getLevelAccessState(
  levelNumber: number,
  accessibleLevelNumbers?: number[] | null,
): { unlocked: boolean; requiresPro: boolean };
