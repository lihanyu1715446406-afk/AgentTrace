import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { apiGet } from "../api/client";
import {
  getApiKey,
  getProjectId,
  setApiKey as persistApiKey,
  setProjectId as persistProjectId,
} from "../apiKey";
import type { ProjectRead } from "../types";

interface ProjectContextValue {
  projects: ProjectRead[];
  projectsLoading: boolean;
  projectsError: string | null;
  reloadProjects: () => void;
  projectId: string;
  apiKey: string;
  ready: boolean;
  projectName: string | null;
  setSelection: (projectId: string, apiKey: string) => void;
  settingsOpen: boolean;
  openSettings: () => void;
  closeSettings: () => void;
}

const ProjectContext = createContext<ProjectContextValue | null>(null);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const [projects, setProjects] = useState<ProjectRead[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(true);
  const [projectsError, setProjectsError] = useState<string | null>(null);
  const [projectId, setProjectIdState] = useState<string>(() => getProjectId());
  const [apiKey, setApiKeyState] = useState<string>(() => getApiKey());
  const [settingsOpen, setSettingsOpen] = useState(false);

  const loadProjects = useCallback(() => {
    setProjectsLoading(true);
    setProjectsError(null);
    apiGet<ProjectRead[]>("/projects")
      .then(setProjects)
      .catch((e: unknown) =>
        setProjectsError(e instanceof Error ? e.message : String(e))
      )
      .finally(() => setProjectsLoading(false));
  }, []);

  useEffect(() => {
    loadProjects();
  }, [loadProjects]);

  const setSelection = useCallback((pid: string, key: string) => {
    setProjectIdState(pid);
    setApiKeyState(key);
    persistProjectId(pid);
    persistApiKey(key);
  }, []);

  // 未选择项目、或本地缓存的项目已被删除时，自动落到第一个项目；
  // 仍需用户填写 Key，不会凭空获得访问权限。
  useEffect(() => {
    if (projectsLoading || projects.length === 0) return;
    const exists = projects.some((p) => p.project_id === projectId);
    if (!exists) {
      setSelection(projects[0].project_id, apiKey);
    }
  }, [apiKey, projectId, projects, projectsLoading, setSelection]);

  const openSettings = useCallback(() => setSettingsOpen(true), []);
  const closeSettings = useCallback(() => setSettingsOpen(false), []);

  const value = useMemo<ProjectContextValue>(
    () => ({
      projects,
      projectsLoading,
      projectsError,
      reloadProjects: loadProjects,
      projectId,
      apiKey,
      ready: Boolean(projectId && apiKey),
      projectName:
        projects.find((p) => p.project_id === projectId)?.name ?? null,
      setSelection,
      settingsOpen,
      openSettings,
      closeSettings,
    }),
    [
      projects,
      projectsLoading,
      projectsError,
      loadProjects,
      projectId,
      apiKey,
      setSelection,
      settingsOpen,
      openSettings,
      closeSettings,
    ]
  );

  return (
    <ProjectContext.Provider value={value}>{children}</ProjectContext.Provider>
  );
}

export function useProject(): ProjectContextValue {
  const ctx = useContext(ProjectContext);
  if (!ctx) {
    throw new Error("useProject 必须在 ProjectProvider 内使用");
  }
  return ctx;
}
