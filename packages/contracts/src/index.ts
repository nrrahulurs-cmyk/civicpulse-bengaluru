export type LanguageCode = "en" | "kn";

export const USER_ROLES = [
  "citizen",
  "field_worker",
  "ward_officer",
  "dept_officer",
  "supervisor",
  "corp_admin",
  "gba_admin",
  "auditor",
] as const;

export type UserRole = (typeof USER_ROLES)[number];

export const CORPORATION_CODES = ["WEST", "NORTH", "SOUTH", "CENTRAL", "EAST"] as const;

export type CorporationCode = (typeof CORPORATION_CODES)[number];

export interface BengaluruCorporation {
  readonly code: CorporationCode;
  readonly nameEn: string;
  readonly nameKn: string;
  readonly officialWardCount: number;
}

export const BENGALURU_CORPORATIONS: readonly BengaluruCorporation[] = [
  {
    code: "WEST",
    nameEn: "Bengaluru West City Corporation",
    nameKn: "ಬೆಂಗಳೂರು ಪಶ್ಚಿಮ ನಗರ ಪಾಲಿಕೆ",
    officialWardCount: 112,
  },
  {
    code: "NORTH",
    nameEn: "Bengaluru North City Corporation",
    nameKn: "ಬೆಂಗಳೂರು ಉತ್ತರ ನಗರ ಪಾಲಿಕೆ",
    officialWardCount: 72,
  },
  {
    code: "SOUTH",
    nameEn: "Bengaluru South City Corporation",
    nameKn: "ಬೆಂಗಳೂರು ದಕ್ಷಿಣ ನಗರ ಪಾಲಿಕೆ",
    officialWardCount: 72,
  },
  {
    code: "CENTRAL",
    nameEn: "Bengaluru Central City Corporation",
    nameKn: "ಬೆಂಗಳೂರು ಕೇಂದ್ರ ನಗರ ಪಾಲಿಕೆ",
    officialWardCount: 63,
  },
  {
    code: "EAST",
    nameEn: "Bengaluru East City Corporation",
    nameKn: "ಬೆಂಗಳೂರು ಪೂರ್ವ ನಗರ ಪಾಲಿಕೆ",
    officialWardCount: 50,
  },
] as const;

export const GRIEVANCE_STATUSES = [
  "Submitted",
  "Triaged",
  "Assigned",
  "Field Inspection",
  "In Progress",
  "Pending Verification",
  "Resolved",
  "Escalated",
  "Reopened",
  "Rejected",
] as const;

export type GrievanceStatus = (typeof GRIEVANCE_STATUSES)[number];

export const GRIEVANCE_PRIORITIES = ["Critical", "High", "Medium", "Low"] as const;

export type GrievancePriority = (typeof GRIEVANCE_PRIORITIES)[number];

export const CATEGORY_CODES = [
  "water",
  "roads",
  "waste_management",
  "electricity",
  "street_lights",
  "public_safety",
  "public_health",
  "sanitation_drainage",
  "other",
] as const;

export type GrievanceCategoryCode = (typeof CATEGORY_CODES)[number];

export interface HealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
}

export interface ReadinessResponse {
  status: "ready" | "degraded";
  database: "ok" | "error";
  ml_model: "loaded" | "missing";
  jurisdiction_data?: "ok" | "error";
  dataset_version?: string | null;
  official_wards?: number;
}

export interface ApiErrorEnvelope {
  detail: string;
  detail_kn?: string;
  code: string;
  request_id: string;
}

export interface CorporationSummary {
  corporation_id: number;
  org_id: number;
  code: CorporationCode | "GBA";
  jurisdiction_code: string;
  name_en: string;
  name_kn: string;
  official_ward_count: number;
  ingested_ward_count: number;
  polygon_loaded: boolean;
  dataset_version: string;
  helpline: string | null;
  portal_url: string | null;
}

export interface CorporationsResponse {
  dataset_version: string;
  total_official_wards: number;
  total_ingested_wards: number;
  gba: CorporationSummary | null;
  corporations: CorporationSummary[];
}

export interface WardBoundingBox {
  min_lat: number | null;
  min_lon: number | null;
  max_lat: number | null;
  max_lon: number | null;
}

export interface WardSummary {
  ward_id: number;
  ward_number: number;
  name_en: string;
  name_kn: string;
  corporation_code: CorporationCode;
  corporation_name_en: string;
  corporation_name_kn: string;
  bbox: WardBoundingBox;
  polygon_loaded: boolean;
  source_dataset: string;
  dataset_version: string;
}

export interface WardsPageResponse {
  total: number;
  limit: number;
  offset: number;
  polygons_loaded: number;
  dataset_version: string;
  items: WardSummary[];
}

export interface AgencySummary {
  agency_code: string;
  org_code: string;
  org_id: number | null;
  org_type: string;
  name_en: string;
  name_kn: string;
  domain_en: string;
  domain_kn: string;
  helpline: string | null;
  portal_url: string | null;
  is_active: boolean;
}

export interface AgenciesResponse {
  dataset_version: string;
  agencies: AgencySummary[];
}
