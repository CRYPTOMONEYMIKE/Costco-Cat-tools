export type RankTier = "Rug-Proof Legend" | "Sharp Scout" | "Needs More Drills";

export type CardKind =
  | "popup"
  | "approval"
  | "token"
  | "bundle"
  | "lock"
  | "honeypot"
  | "dm"
  | "url"
  | "chat"
  | "tx";

export type MissionChoice = {
  id: string;
  label: string;
  correct: boolean;
  feedback: string;
};

export type FactRow = {
  label: string;
  value: string;
  tone?: "neutral" | "warn" | "danger" | "ok";
};

export type MissionCard = {
  kind: CardKind;
  eyebrow: string;
  title: string;
  body: string;
  facts: FactRow[];
  footnote?: string;
};

export type Mission = {
  id: number;
  slug: string;
  title: string;
  scenario: string;
  prompt: string;
  card: MissionCard;
  choices: MissionChoice[];
  proRule: string;
};

export type MissionAnswer = {
  missionId: number;
  choiceId: string;
  correct: boolean;
  firstTry: boolean;
};

export type CertificateData = {
  handle: string;
  score: number;
  total: number;
  rank: RankTier;
  completedOn: string;
};

export const MISSION_COUNT = 10;
export const DEFAULT_HANDLE = "Costco Cat Scout";
export const HANDLE_MAX_LENGTH = 24;
export const CERT_WIDTH = 1200;
export const CERT_HEIGHT = 675;
