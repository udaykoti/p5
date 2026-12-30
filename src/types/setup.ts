export type TargetOS = 'windows' | 'linux';

export type NodeRole = 'master' | 'worker';

export type ActiveSection =
  | 'overview'
  | 'master'
  | 'worker'
  | 'backend'
  | 'render'
  | 'distributed'
  | 'scheduling'
  | 'dataset'
  | 'files'
  | 'checklist';

export type FileCategory = 'code' | 'config' | 'placeholder';

export interface EnvironmentProfile {
  masterOs: TargetOS;
  workerOs: TargetOS;
  blenderVersion: string;
  hardwareProfile: string;
  masterLanIp: string;
  subnetCidr: string;
  apiPort: number;
  redisPort: number;
  repoUrl: string;
}

export interface ProjectFileEntry {
  path: string;
  order: number;
  category: FileCategory;
  language: string;
  summary: string;
  content: string;
}

export interface ChecklistItem {
  id: string;
  group:
    | 'Target Confirmation'
    | 'Repository & Config'
    | 'Master Node'
    | 'Worker Nodes'
    | 'Blender & LAN'
    | 'Phase 2 Backend & DB'
    | 'Phase 3 Render Engine'
    | 'Phase 4 Distributed'
    | 'Phase 5 Scheduling'
    | 'Phase 6 Dataset';
  label: string;
  detail: string;
  role: 'both' | 'master' | 'worker';
}
