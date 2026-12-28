"use client";

import { Suspense, useState, useEffect, useCallback, useRef } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useUser, useAuth } from "@clerk/nextjs";
import {
  Plus,
  Folder,
  Trash2,
  History,
  TrendingUp,
  Zap,
  Award,
  Upload as UploadIcon,
  X,
  FileText,
  Loader2,
  AlertCircle,
  Check,
  ArrowRight,
  KeyRound,
  Database,
} from "lucide-react";
import { Header } from "@/components/header";
import { Footer } from "@/components/footer";
import { PromptOptimizer } from "@/components/prompt-optimizer";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import {
  api,
  SUPPORTED_FILE_ACCEPT,
  type Project,
  type ProjectFileItem,
  type PromptHistoryItem,
} from "@/lib/api";
import { useClerkEnabled } from "@/components/clerk-status";
import { middleTruncateFilename } from "@/lib/format";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

type DashboardTab = "optimize" | "projects" | "history";

function getScoreBg(score: number): string {
  if (score >= 80) return "bg-[#ffd731]";
  if (score >= 60) return "bg-[#e9ccff]";
  return "bg-[#fb4903]";
}

export default function DashboardPage() {
  const clerkEnabled = useClerkEnabled();
  if (!clerkEnabled) {
    return (
      <div className="flex min-h-svh flex-col bg-white text-black">
        <Header />
        <main className="flex-1 bg-[#dceeff] border-y border-black">
          <div className="page-container py-12 sm:py-16">
            <div className="max-w-3xl mx-auto space-y-6">
              <div className="slush-card-lg bg-white border border-black rounded-[28px] p-6 sm:p-10 space-y-6">
                <div className="flex items-start gap-4">
                  <span className="w-12 h-12 rounded-2xl border border-black bg-[#ffd731] flex items-center justify-center shrink-0">
                    <KeyRound
                      className="w-6 h-6 text-black"
                      aria-hidden="true"
                    />
                  </span>
                  <div className="space-y-2">
                    <h1 className="slush-display text-3xl sm:text-4xl font-extrabold tracking-tight text-black">
                      SIGN-IN NOT ENABLED
                    </h1>
                    <p className="text-base text-black/75 leading-relaxed">
                      Personal workspaces, context file uploads, and saved
                      history are turned off on this instance. The Workbench,
                      Builder, Compare, and Templates are ready to use without
                      an account.
                    </p>
                  </div>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                  <div className="slush-card bg-[#dceeff] border border-black rounded-[22px] p-5 space-y-2">
                    <div className="flex items-center gap-2 font-bold text-black">
                      <KeyRound className="w-4 h-4 shrink-0" aria-hidden="true" />
                      <span>Accounts &amp; Sign-In</span>
                    </div>
                    <p className="text-sm text-black/80 leading-relaxed">
                      Connect authentication to unlock personal projects and
                      private history.
                    </p>
                  </div>

                  <div className="slush-card bg-[#e9ccff] border border-black rounded-[22px] p-5 space-y-2">
                    <div className="flex items-center gap-2 font-bold text-black">
                      <Database className="w-4 h-4 shrink-0" aria-hidden="true" />
                      <span>Files &amp; Context Storage</span>
                    </div>
                    <p className="text-sm text-black/80 leading-relaxed">
                      Connect workspace storage to attach PDFs, Markdown docs,
                      and code files to your prompts.
                    </p>
                  </div>
                </div>

                <div className="pt-2 space-y-3">
                  <p className="text-sm font-bold text-black">
                    Jump right into the tools:
                  </p>
                  <div className="flex flex-wrap gap-2.5">
                    <Link
                      href="/#workbench"
                      className="slush-cta min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-black px-5 text-sm font-semibold text-white hover:bg-black/85 transition-colors"
                    >
                      <span>Workbench</span>
                      <ArrowRight className="w-4 h-4 shrink-0" aria-hidden="true" />
                    </Link>
                    <Link
                      href="/builder"
                      className="slush-ghost min-h-[44px] inline-flex items-center rounded-full border border-black bg-white px-5 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors"
                    >
                      Builder
                    </Link>
                    <Link
                      href="/compare"
                      className="slush-ghost min-h-[44px] inline-flex items-center rounded-full border border-black bg-white px-5 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors"
                    >
                      Compare
                    </Link>
                    <Link
                      href="/templates"
                      className="slush-ghost min-h-[44px] inline-flex items-center rounded-full border border-black bg-white px-5 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors"
                    >
                      Templates
                    </Link>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </main>
        <Footer />
      </div>
    );
  }

  return <AuthenticatedDashboard />;
}

function DashboardTabParamSync({
  onTabParam,
}: {
  onTabParam: (tab: string) => void;
}) {
  const searchParams = useSearchParams();
  const tabParam = searchParams.get("tab");
  const lastHandledRef = useRef<string | null>(null);

  useEffect(() => {
    if (!tabParam || lastHandledRef.current === tabParam) return;
    lastHandledRef.current = tabParam;
    queueMicrotask(() => onTabParam(tabParam));
  }, [tabParam, onTabParam]);

  return null;
}

function AuthenticatedDashboard() {
  const { user, isLoaded } = useUser();
  const { getToken } = useAuth();
  const fileInputRef = useRef<HTMLInputElement>(null);
  const uploadCardRef = useRef<HTMLButtonElement>(null);

  const [activeTab, setActiveTab] = useState<DashboardTab>("optimize");
  const [projects, setProjects] = useState<Project[]>([]);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const [pendingDeleteProjectId, setPendingDeleteProjectId] = useState<
    string | null
  >(null);
  const [history, setHistory] = useState<PromptHistoryItem[]>([]);
  const [historyLimit, setHistoryLimit] = useState<number>(10);
  const [newProjectName, setNewProjectName] = useState("");
  const [projectNameError, setProjectNameError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);
  const [isDeletingProjectId, setIsDeletingProjectId] = useState<string | null>(
    null
  );
  const [isLoadingProjects, setIsLoadingProjects] = useState(true);
  const [isLoadingHistory, setIsLoadingHistory] = useState(false);
  const [projectFiles, setProjectFiles] = useState<ProjectFileItem[]>([]);
  const [isLoadingFiles, setIsLoadingFiles] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const projectsRequestIdRef = useRef(0);
  const filesRequestIdRef = useRef(0);
  const historyRequestIdRef = useRef(0);

  // Invalidate any in-flight async requests on unmount
  useEffect(() => {
    return () => {
      projectsRequestIdRef.current += 1;
      filesRequestIdRef.current += 1;
      historyRequestIdRef.current += 1;
    };
  }, []);

  // Sync Clerk auth token refresh callback with API client
  useEffect(() => {
    let active = true;
    async function syncToken() {
      if (user) {
        api.setTokenRefreshCallback(async () => getToken());
        const token = await getToken();
        if (active) {
          api.setToken(token);
        }
      } else {
        api.setTokenRefreshCallback(null);
        api.setToken(null);
      }
    }
    syncToken();
    return () => {
      active = false;
      api.setTokenRefreshCallback(null);
    };
  }, [user, getToken]);

  const handleTabParam = useCallback(
    (tab: string) => {
      if (tab === "projects") {
        setActiveTab("projects");
      } else if (tab === "history") {
        setActiveTab("history");
      } else if (tab === "upload") {
        uploadCardRef.current?.scrollIntoView({
          behavior: "smooth",
          block: "center",
        });
        uploadCardRef.current?.focus();
      }
    },
    []
  );

  const fetchProjectFiles = useCallback(
    async (projectId: string) => {
      const requestId = ++filesRequestIdRef.current;
      setIsLoadingFiles(true);
      try {
        const token = await getToken();
        if (requestId !== filesRequestIdRef.current) return;
        api.setToken(token);
        const res = await api.listProjectFiles(projectId);
        if (requestId !== filesRequestIdRef.current) return;
        setProjectFiles(res.files);
      } catch (error) {
        if (requestId !== filesRequestIdRef.current) return;
        console.error("[Dashboard] Failed to load project files:", error);
        setProjectFiles([]);
      } finally {
        if (requestId === filesRequestIdRef.current) {
          setIsLoadingFiles(false);
        }
      }
    },
    [getToken]
  );

  const selectedProjectId = selectedProject?.id ?? null;

  // Load user's projects
  useEffect(() => {
    if (!isLoaded) return;
    const requestId = ++projectsRequestIdRef.current;

    Promise.resolve().then(async () => {
      if (requestId !== projectsRequestIdRef.current) return;
      if (!user) {
        setIsLoadingProjects(false);
        return;
      }
      try {
        const token = await getToken();
        if (requestId !== projectsRequestIdRef.current) return;
        api.setToken(token);
        const response = await api.listProjects();
        if (requestId !== projectsRequestIdRef.current) return;
        setProjects(response.projects);
      } catch (error) {
        if (requestId !== projectsRequestIdRef.current) return;
        console.error("Failed to load projects:", error);
        toast.error(
          error instanceof Error ? error.message : "Failed to load projects"
        );
      } finally {
        if (requestId === projectsRequestIdRef.current) {
          setIsLoadingProjects(false);
        }
      }
    });
  }, [user, isLoaded, getToken]);

  // Load persisted files when selected project changes
  useEffect(() => {
    const requestId = ++filesRequestIdRef.current;
    if (!user || !selectedProjectId) {
      Promise.resolve().then(() => {
        if (requestId !== filesRequestIdRef.current) return;
        setProjectFiles([]);
        setIsLoadingFiles(false);
      });
      return;
    }
    Promise.resolve().then(() => {
      if (requestId !== filesRequestIdRef.current) return;
      void fetchProjectFiles(selectedProjectId);
    });
  }, [user, selectedProjectId, fetchProjectFiles]);

  // Load prompt history (filtered by selectedProject when set)
  useEffect(() => {
    const requestId = ++historyRequestIdRef.current;
    Promise.resolve().then(async () => {
      if (requestId !== historyRequestIdRef.current) return;
      if (!user) {
        setHistory([]);
        setIsLoadingHistory(false);
        return;
      }
      setIsLoadingHistory(true);
      try {
        const token = await getToken();
        if (requestId !== historyRequestIdRef.current) return;
        api.setToken(token);
        const response = await api.getHistory(
          historyLimit,
          selectedProjectId ?? undefined
        );
        if (requestId !== historyRequestIdRef.current) return;
        setHistory(response.history);
      } catch (error) {
        if (requestId !== historyRequestIdRef.current) return;
        console.error("[Dashboard] Failed to load history:", error);
        toast.error(
          error instanceof Error ? error.message : "Failed to load history"
        );
      } finally {
        if (requestId === historyRequestIdRef.current) {
          setIsLoadingHistory(false);
        }
      }
    });
  }, [user, historyLimit, selectedProjectId, getToken]);

  const handleCreateProject = async () => {
    const trimmed = newProjectName.trim();
    if (!trimmed) {
      setProjectNameError("Enter a short name for your project first.");
      return;
    }
    setProjectNameError(null);

    setIsCreating(true);
    try {
      const token = await getToken();
      api.setToken(token);

      const project = await api.createProject(trimmed);
      setProjects((prev) => [project, ...prev]);
      setNewProjectName("");
      setSelectedProject(project);
      toast.success(`Created "${project.name}" and selected it.`);
    } catch (error) {
      console.error("Failed to create project:", error);
      toast.error(
        error instanceof Error ? error.message : "Failed to create project"
      );
    } finally {
      setIsCreating(false);
    }
  };

  const handleDeleteProject = async (project: Project) => {
    setIsDeletingProjectId(project.id);
    try {
      const token = await getToken();
      api.setToken(token);

      await api.deleteProject(project.id);
      setProjects((prev) => prev.filter((p) => p.id !== project.id));
      if (selectedProject?.id === project.id) {
        setSelectedProject(null);
        setProjectFiles([]);
      }
      setPendingDeleteProjectId(null);
      toast.success(`Deleted "${project.name}"`);
    } catch (error) {
      console.error("Failed to delete project:", error);
      toast.error(
        error instanceof Error ? error.message : "Failed to delete project"
      );
    } finally {
      setIsDeletingProjectId(null);
    }
  };

  const handleFileUpload = async (file: File, targetProjectId: string) => {
    try {
      const token = await getToken();
      api.setToken(token);

      const result = await api.uploadContextFile(targetProjectId, file);
      if (result.status === "indexed") {
        toast.success(
          `${middleTruncateFilename(result.filename, 28)} indexed (${result.vectors_stored} vector chunks)`
        );
      } else if (result.status === "stored_embedding_failed") {
        toast.warning(
          `${middleTruncateFilename(result.filename, 28)} uploaded. Embeddings failed, so TF-IDF fallback is active.`
        );
      } else {
        toast.success(
          `${middleTruncateFilename(result.filename, 28)} uploaded (${result.chunks_created} chunks; TF-IDF fallback active)`
        );
      }
    } catch (error) {
      console.error("Failed to upload file:", error);
      toast.error(
        error instanceof Error ? error.message : "Failed to upload file"
      );
    }
  };

  const handleDeleteFile = async (filename: string) => {
    if (!selectedProject) return;
    try {
      const token = await getToken();
      api.setToken(token);
      await api.deleteProjectFile(selectedProject.id, filename);
      setProjectFiles((prev) => prev.filter((f) => f.name !== filename));
      toast.success(`Removed ${middleTruncateFilename(filename, 28)}`);
    } catch (error) {
      toast.error(
        error instanceof Error ? error.message : "Failed to remove file"
      );
    }
  };

  const triggerProjectUpload = () => {
    if (!selectedProject) {
      setActiveTab("projects");
      toast.info("Select or create a project first to upload context files.");
      return;
    }
    fileInputRef.current?.click();
  };

  // Derived stats
  const totalPrompts = history.length;
  const avgScore =
    history.length > 0
      ? Math.round(
          history.reduce((sum, h) => sum + h.score, 0) / history.length
        )
      : 0;
  const agentCounts = history.reduce((acc, h) => {
    acc[h.agent_used] = (acc[h.agent_used] || 0) + 1;
    return acc;
  }, {} as Record<string, number>);
  const favoriteAgent =
    Object.keys(agentCounts).length > 0
      ? Object.entries(agentCounts).sort((a, b) => b[1] - a[1])[0][0]
      : "None yet";

  // Flat skeleton while Clerk hydrates
  if (!isLoaded) {
    return (
      <div className="flex min-h-svh flex-col bg-white text-black">
        <Header />
        <main className="flex-1" aria-busy="true" aria-label="Loading workspace">
          <section className="bg-[#cccccc] border-b border-black">
            <div className="page-container py-10 sm:py-14 space-y-6">
              <div className="slush-skeleton h-12 w-72 rounded-2xl bg-[#e9e9e9]" />
              <div className="slush-skeleton h-28 w-full max-w-2xl rounded-[28px] bg-[#e9e9e9]" />
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="slush-skeleton h-24 rounded-[24px] bg-[#e9e9e9]" />
                <div className="slush-skeleton h-24 rounded-[24px] bg-[#e9e9e9]" />
                <div className="slush-skeleton h-24 rounded-[24px] bg-[#e9e9e9]" />
              </div>
            </div>
          </section>
          <section className="bg-white">
            <div className="page-container py-10 space-y-6">
              <div className="flex gap-2">
                <div className="slush-skeleton h-11 w-28 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-11 w-28 rounded-full bg-[#e9e9e9]" />
                <div className="slush-skeleton h-11 w-28 rounded-full bg-[#e9e9e9]" />
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="slush-skeleton h-80 rounded-[28px] bg-[#e9e9e9]" />
                <div className="slush-skeleton h-80 rounded-[28px] bg-[#e9e9e9]" />
              </div>
            </div>
          </section>
        </main>
        <Footer />
      </div>
    );
  }

  if (!user) {
    return (
      <div className="flex min-h-svh flex-col bg-white text-black">
        <Header />
        <main className="flex-1 bg-[#dceeff] flex items-center justify-center p-4 sm:p-6">
          <div className="slush-card-lg bg-white border border-black rounded-[28px] p-8 sm:p-10 text-center max-w-md w-full space-y-5">
            <div className="w-14 h-14 mx-auto rounded-full border border-black bg-[#ffd731] flex items-center justify-center">
              <KeyRound className="w-6 h-6 text-black" aria-hidden="true" />
            </div>
            <div className="space-y-2">
              <h1 className="text-2xl font-bold text-black">Sign In Required</h1>
              <p className="text-sm text-black/75 leading-relaxed">
                Sign in to manage projects, upload context files, and track your
                prompt optimization history.
              </p>
            </div>
            <div className="flex flex-col sm:flex-row gap-3 pt-1">
              <Link
                href="/sign-in"
                className="slush-cta flex-1 min-h-[44px] inline-flex items-center justify-center rounded-full border border-black bg-black px-5 text-sm font-semibold text-white hover:bg-black/85 transition-colors"
              >
                Sign In
              </Link>
              <Link
                href="/#workbench"
                className="slush-ghost flex-1 min-h-[44px] inline-flex items-center justify-center rounded-full border border-black bg-white px-5 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors"
              >
                Open Workbench
              </Link>
            </div>
          </div>
        </main>
        <Footer />
      </div>
    );
  }

  return (
    <div className="flex min-h-svh flex-col bg-white text-black">
      <Suspense fallback={null}>
        <DashboardTabParamSync onTabParam={handleTabParam} />
      </Suspense>
      <Header />

      {/* Hidden shared file input triggered by Violet Upload Card & Optimize Bar */}
      <input
        ref={fileInputRef}
        type="file"
        id="context-file-upload"
        aria-label="Upload context files to selected project"
        className="hidden"
        accept={SUPPORTED_FILE_ACCEPT}
        multiple
        onChange={async (e) => {
          const files = Array.from(e.target.files || []);
          e.target.value = "";
          if (!files.length) return;
          if (!selectedProject) {
            toast.error("Select a project first to attach context files.");
            setActiveTab("projects");
            return;
          }
          const targetProjectId = selectedProject.id;
          const maxFiles = 2;
          const batch = files.slice(0, maxFiles);
          if (files.length > maxFiles) {
            toast.error(`You can upload up to ${maxFiles} files at a time.`);
          }
          setIsUploading(true);
          try {
            for (const file of batch) {
              await handleFileUpload(file, targetProjectId);
            }
          } finally {
            await fetchProjectFiles(targetProjectId);
            setIsUploading(false);
          }
        }}
      />

      <main className="flex-1">
        {/* Concrete Gray Hero Band */}
        <section className="bg-[#cccccc] border-b border-black">
          <div className="page-container py-8 sm:py-12 space-y-6 sm:space-y-8">
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-end">
              {/* Heading & Active Project Pill */}
              <div className="lg:col-span-7 space-y-3">
                <span className="slush-badge inline-flex items-center gap-2 rounded-full border border-black bg-white px-3.5 py-1 text-xs font-bold text-black">
                  <span>Welcome back, {user.firstName || "User"}</span>
                </span>
                <h1 className="slush-display text-4xl sm:text-5xl lg:text-6xl font-extrabold tracking-tight text-black leading-[1.02]">
                  PROJECTS &amp; FILES
                </h1>
                <p className="text-base text-black/80 max-w-xl leading-relaxed">
                  {selectedProject
                    ? `Active project: ${selectedProject.name}. Upload PDF, DOCX, Markdown, TXT, CSV, JSON, or code to ground your optimizations.`
                    : "Pick or create a project to attach context files and keep your prompt history organized."}
                </p>
              </div>

              {/* Signature Split #5c4ade Voltage Violet Upload Card */}
              <div className="lg:col-span-5">
                <button
                  ref={uploadCardRef}
                  type="button"
                  onClick={triggerProjectUpload}
                  disabled={isUploading}
                  className="w-full min-h-[112px] flex items-stretch rounded-[28px] border border-black bg-[#5c4ade] overflow-hidden text-left transition-colors hover:bg-[#503fd1] focus-visible:outline-2 focus-visible:outline-black focus-visible:outline-offset-2 disabled:opacity-65 cursor-pointer"
                >
                  {/* White inner icon panel */}
                  <span className="w-24 sm:w-28 bg-white border-r border-black flex items-center justify-center shrink-0">
                    {isUploading ? (
                      <Loader2
                        className="w-8 h-8 text-black animate-spin"
                        aria-hidden="true"
                      />
                    ) : (
                      <UploadIcon
                        className="w-8 h-8 text-black"
                        aria-hidden="true"
                      />
                    )}
                  </span>
                  {/* Voltage Violet label panel */}
                  <span className="flex-1 p-4 sm:p-5 flex flex-col justify-center gap-1 text-white min-w-0">
                    <span className="text-xs font-bold uppercase tracking-wider text-white/90">
                      {selectedProject ? "Context Upload" : "Step 1"}
                    </span>
                    <span className="text-lg sm:text-xl font-extrabold leading-tight truncate">
                      {isUploading
                        ? "Uploading file..."
                        : selectedProject
                        ? "Add Context Files"
                        : "Select a Project First"}
                    </span>
                    <span className="text-xs text-white/90">
                      {selectedProject
                        ? `Attach to ${middleTruncateFilename(selectedProject.name, 22)}`
                        : "Open Projects tab to create or pick one"}
                    </span>
                  </span>
                </button>
              </div>
            </div>

            {/* Quick Stats Row (flat tiles, zero heavy nesting) */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 sm:gap-4">
              <div className="slush-card bg-white border border-black rounded-[24px] p-5 flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-bold uppercase tracking-wider text-black/70">
                    Recent Prompts
                  </p>
                  <p className="text-3xl font-extrabold text-black tabular-nums mt-1">
                    {totalPrompts}
                  </p>
                </div>
                <span className="w-11 h-11 rounded-full border border-black bg-[#dceeff] flex items-center justify-center shrink-0">
                  <Zap className="w-5 h-5 text-black" aria-hidden="true" />
                </span>
              </div>

              <div className="slush-card bg-[#ffd731] border border-black rounded-[24px] p-5 flex items-center justify-between gap-4">
                <div>
                  <p className="text-xs font-bold uppercase tracking-wider text-black/80">
                    Avg Score{history.length > 0 ? ` (last ${history.length})` : ""}
                  </p>
                  <p className="text-3xl font-extrabold text-black tabular-nums mt-1">
                    {avgScore}/100
                  </p>
                </div>
                <span className="w-11 h-11 rounded-full border border-black bg-white flex items-center justify-center shrink-0">
                  <TrendingUp
                    className="w-5 h-5 text-black"
                    aria-hidden="true"
                  />
                </span>
              </div>

              <div className="slush-card bg-[#e9ccff] border border-black rounded-[24px] p-5 flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <p className="text-xs font-bold uppercase tracking-wider text-black/80">
                    Favorite Agent{history.length > 0 ? ` (last ${history.length})` : ""}
                  </p>
                  <p className="text-2xl sm:text-3xl font-extrabold text-black capitalize truncate mt-1">
                    {favoriteAgent}
                  </p>
                </div>
                <span className="w-11 h-11 rounded-full border border-black bg-white flex items-center justify-center shrink-0">
                  <Award className="w-5 h-5 text-black" aria-hidden="true" />
                </span>
              </div>
            </div>
          </div>
        </section>

        {/* Paper White Main Workspace Band */}
        <section className="bg-white">
          <div className="page-container py-8 sm:py-12">
            <Tabs
              value={activeTab}
              onValueChange={(v) => setActiveTab(v as DashboardTab)}
              className="space-y-6"
            >
              {/* Pill Tabs */}
              <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
                <TabsList className="h-auto bg-transparent p-0 inline-flex flex-wrap gap-2 justify-start">
                  <TabsTrigger
                    value="optimize"
                    className={cn(
                      "min-h-[44px] rounded-full border border-black px-5 text-sm font-semibold transition-colors shadow-none cursor-pointer",
                      "data-[state=active]:bg-black data-[state=active]:text-white data-[state=active]:shadow-none",
                      "data-[state=inactive]:bg-white data-[state=inactive]:text-black hover:data-[state=inactive]:bg-[#e9e9e9]"
                    )}
                  >
                    Optimize
                  </TabsTrigger>
                  <TabsTrigger
                    value="projects"
                    className={cn(
                      "min-h-[44px] rounded-full border border-black px-5 text-sm font-semibold transition-colors shadow-none cursor-pointer",
                      "data-[state=active]:bg-black data-[state=active]:text-white data-[state=active]:shadow-none",
                      "data-[state=inactive]:bg-white data-[state=inactive]:text-black hover:data-[state=inactive]:bg-[#e9e9e9]"
                    )}
                  >
                    Projects
                    {projects.length > 0 && (
                      <span className="ml-2 inline-flex items-center justify-center rounded-full px-2 py-0.5 text-xs font-bold tabular-nums border border-current">
                        {projects.length}
                      </span>
                    )}
                  </TabsTrigger>
                  <TabsTrigger
                    value="history"
                    className={cn(
                      "min-h-[44px] rounded-full border border-black px-5 text-sm font-semibold transition-colors shadow-none cursor-pointer",
                      "data-[state=active]:bg-black data-[state=active]:text-white data-[state=active]:shadow-none",
                      "data-[state=inactive]:bg-white data-[state=inactive]:text-black hover:data-[state=inactive]:bg-[#e9e9e9]"
                    )}
                  >
                    History
                  </TabsTrigger>
                </TabsList>

                {selectedProject && (
                  <div className="inline-flex items-center gap-2 self-start sm:self-auto">
                    <span className="slush-badge inline-flex items-center gap-1.5 rounded-full border border-black bg-[#dceeff] px-3.5 py-1.5 text-xs font-bold text-black">
                      <Folder className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
                      <span className="max-w-44 truncate">
                        {selectedProject.name}
                      </span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setSelectedProject(null)}
                      aria-label={`Deselect project ${selectedProject.name}`}
                      className="min-h-[44px] min-w-[44px] rounded-full border border-black bg-white hover:bg-[#e9e9e9] flex items-center justify-center transition-colors cursor-pointer"
                    >
                      <X className="w-4 h-4 text-black" aria-hidden="true" />
                    </button>
                  </div>
                )}
              </div>

              {/* OPTIMIZE TAB */}
              <TabsContent value="optimize" className="space-y-6 mt-0">
                {/* Active Project & Persisted Files Strip */}
                <div className="slush-card bg-[#dceeff] border border-black rounded-[24px] p-4 sm:p-5 space-y-4">
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
                    <div className="flex items-center gap-3 min-w-0">
                      <span className="w-11 h-11 rounded-2xl border border-black bg-white flex items-center justify-center shrink-0">
                        <Folder
                          className="h-5 w-5 text-black"
                          aria-hidden="true"
                        />
                      </span>
                      <div className="min-w-0">
                        <p className="text-sm font-bold text-black truncate">
                          {selectedProject
                            ? `Working on: ${selectedProject.name}`
                            : "No project selected"}
                        </p>
                        <p className="text-xs sm:text-sm text-black/75">
                          {selectedProject
                            ? "Prompts use this project's context files and save under it."
                            : "Pick or create a project to attach context files for RAG grounding."}
                        </p>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 flex-wrap">
                      {selectedProject ? (
                        <>
                          <button
                            type="button"
                            disabled={isUploading}
                            onClick={triggerProjectUpload}
                            className="slush-ghost min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-white px-4 text-xs sm:text-sm font-semibold text-black hover:bg-[#e9e9e9] disabled:opacity-55 transition-colors whitespace-nowrap cursor-pointer"
                          >
                            {isUploading ? (
                              <Loader2
                                className="h-4 w-4 animate-spin shrink-0"
                                aria-hidden="true"
                              />
                            ) : (
                              <UploadIcon
                                className="h-4 w-4 shrink-0"
                                aria-hidden="true"
                              />
                            )}
                            <span>
                              {isUploading ? "Uploading..." : "Add Context Files"}
                            </span>
                          </button>
                          {projectFiles.length > 0 && (
                            <span className="slush-badge inline-flex items-center rounded-full border border-black bg-[#ffd731] px-3 py-1 text-xs font-bold text-black tabular-nums">
                              {projectFiles.length} file
                              {projectFiles.length !== 1 ? "s" : ""}
                            </span>
                          )}
                        </>
                      ) : (
                        <button
                          type="button"
                          onClick={() => setActiveTab("projects")}
                          className="slush-cta min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-black px-5 text-xs sm:text-sm font-semibold text-white hover:bg-black/85 transition-colors whitespace-nowrap cursor-pointer"
                        >
                          <span>Choose Project</span>
                          <ArrowRight
                            className="w-4 h-4 shrink-0"
                            aria-hidden="true"
                          />
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Persisted Project Files Preview */}
                  {selectedProject &&
                    (isLoadingFiles || projectFiles.length > 0) && (
                      <div className="pt-4 border-t border-black/15 space-y-2.5">
                        <p className="text-xs font-bold uppercase tracking-wider text-black/75">
                          Context Files (PDF, DOCX, MD, TXT, CSV, JSON, code)
                        </p>
                        {isLoadingFiles ? (
                          <div className="flex flex-wrap gap-2">
                            <div className="slush-skeleton h-9 w-40 rounded-full bg-[#e9e9e9]" />
                            <div className="slush-skeleton h-9 w-32 rounded-full bg-[#e9e9e9]" />
                          </div>
                        ) : (
                          <div className="flex flex-wrap gap-2">
                            {projectFiles.map((file) => (
                              <span
                                key={file.path}
                                title={file.name}
                                className="inline-flex items-center gap-1.5 rounded-full border border-black bg-white pl-3.5 pr-0 py-0 min-h-[44px] text-xs font-semibold text-black max-w-full"
                              >
                                <FileText
                                  className="w-3.5 h-3.5 shrink-0"
                                  aria-hidden="true"
                                />
                                <span className="truncate max-w-44">
                                  {middleTruncateFilename(file.name, 26)}
                                </span>
                                <button
                                  type="button"
                                  onClick={() => handleDeleteFile(file.name)}
                                  aria-label={`Remove file ${file.name}`}
                                  title={`Remove ${file.name}`}
                                  className="min-h-[44px] min-w-[44px] rounded-full hover:bg-[#e9e9e9] flex items-center justify-center transition-colors shrink-0 cursor-pointer"
                                >
                                  <X
                                    className="w-4 h-4 text-black"
                                    aria-hidden="true"
                                  />
                                </button>
                              </span>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                </div>

                <PromptOptimizer
                  projectId={selectedProject?.id}
                  onFileUploaded={() => {
                    if (selectedProject) {
                      fetchProjectFiles(selectedProject.id);
                    }
                  }}
                  onResult={async () => {
                    const requestId = ++historyRequestIdRef.current;
                    try {
                      const token = await getToken();
                      if (requestId !== historyRequestIdRef.current) return;
                      api.setToken(token);
                      const response = await api.getHistory(
                        historyLimit,
                        selectedProject?.id
                      );
                      if (requestId !== historyRequestIdRef.current) return;
                      setHistory(response.history);
                    } catch (err) {
                      console.warn(
                        "[Dashboard] Background history refresh failed:",
                        err
                      );
                    }
                  }}
                />
              </TabsContent>

              {/* PROJECTS TAB */}
              <TabsContent value="projects" className="mt-0">
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4 sm:gap-5">
                  {/* Create New Project Card */}
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      handleCreateProject();
                    }}
                    noValidate
                    className="slush-card bg-[#dceeff] border border-dashed border-black rounded-[24px] p-5 sm:p-6 flex flex-col justify-between gap-4"
                  >
                    <div className="space-y-3">
                      <span className="w-11 h-11 rounded-2xl border border-black bg-[#ffd731] flex items-center justify-center">
                        <Plus
                          className="w-5 h-5 text-black"
                          aria-hidden="true"
                        />
                      </span>
                      <div className="space-y-2">
                        <label
                          htmlFor="new-project-name"
                          className="block text-base font-bold text-black"
                        >
                          Create Project
                        </label>
                        <input
                          id="new-project-name"
                          type="text"
                          placeholder="e.g., API Docs Assistant"
                          value={newProjectName}
                          maxLength={100}
                          onChange={(e) => {
                            setNewProjectName(e.target.value);
                            if (projectNameError && e.target.value.trim()) {
                              setProjectNameError(null);
                            }
                          }}
                          disabled={isCreating}
                          aria-invalid={projectNameError ? true : undefined}
                          aria-describedby={
                            projectNameError
                              ? "new-project-name-error"
                              : undefined
                          }
                          className="slush-field w-full min-h-[44px] rounded-full border border-black bg-white px-4 text-base text-black focus-visible:outline-2 focus-visible:outline-black focus-visible:outline-offset-2 disabled:opacity-60"
                        />
                        {projectNameError && (
                          <p
                            id="new-project-name-error"
                            role="alert"
                            className="flex items-center gap-2 text-xs font-semibold text-black"
                          >
                            <span className="inline-flex items-center justify-center w-5 h-5 rounded-full border border-black bg-[#fb4903] shrink-0">
                              <AlertCircle
                                className="w-3.5 h-3.5 text-black"
                                aria-hidden="true"
                              />
                            </span>
                            <span>{projectNameError}</span>
                          </p>
                        )}
                      </div>
                    </div>

                    <button
                      type="submit"
                      disabled={isCreating}
                      className="slush-cta w-full min-h-[44px] inline-flex items-center justify-center gap-2 rounded-full border border-black bg-black px-5 text-sm font-semibold text-white hover:bg-black/85 disabled:opacity-55 transition-colors cursor-pointer"
                    >
                      {isCreating ? (
                        <>
                          <Loader2
                            className="w-4 h-4 animate-spin shrink-0"
                            aria-hidden="true"
                          />
                          <span>Creating...</span>
                        </>
                      ) : (
                        <>
                          <Plus className="w-4 h-4 shrink-0" aria-hidden="true" />
                          <span>Create Project</span>
                        </>
                      )}
                    </button>
                  </form>

                  {/* Loading Skeletons */}
                  {isLoadingProjects ? (
                    <>
                      <div className="slush-skeleton h-52 rounded-[24px] bg-[#e9e9e9] border border-black/15" />
                      <div className="slush-skeleton h-52 rounded-[24px] bg-[#e9e9e9] border border-black/15" />
                    </>
                  ) : projects.length === 0 ? (
                    <div className="slush-card bg-white border border-black rounded-[24px] p-6 sm:p-8 flex flex-col items-center justify-center text-center gap-3 sm:col-span-1 lg:col-span-2">
                      <span className="w-12 h-12 rounded-full border border-black bg-[#e9e9e9] flex items-center justify-center">
                        <Folder
                          className="w-6 h-6 text-black"
                          aria-hidden="true"
                        />
                      </span>
                      <div className="space-y-1">
                        <h3 className="text-base font-bold text-black">
                          No projects yet
                        </h3>
                        <p className="text-sm text-black/70 max-w-sm">
                          Create your first project to organize prompts and
                          attach context files.
                        </p>
                      </div>
                    </div>
                  ) : (
                    projects.map((project) => {
                      const isSelected = selectedProject?.id === project.id;
                      const isConfirmingDelete =
                        pendingDeleteProjectId === project.id;
                      const isDeletingThis =
                        isDeletingProjectId === project.id;

                      return (
                        <div
                          key={project.id}
                          className={cn(
                            "slush-card border border-black rounded-[24px] p-5 sm:p-6 flex flex-col justify-between gap-4 transition-colors",
                            isSelected ? "bg-[#dceeff]" : "bg-white"
                          )}
                        >
                          <div className="flex items-start justify-between gap-3">
                            <span
                              className={cn(
                                "w-11 h-11 rounded-2xl border border-black flex items-center justify-center shrink-0",
                                isSelected ? "bg-[#ffd731]" : "bg-[#e9ccff]"
                              )}
                            >
                              <Folder
                                className="w-5 h-5 text-black"
                                aria-hidden="true"
                              />
                            </span>

                            {!isConfirmingDelete && (
                              <button
                                type="button"
                                onClick={() =>
                                  setPendingDeleteProjectId(project.id)
                                }
                                aria-label={`Delete project ${project.name}`}
                                className="min-h-[44px] min-w-[44px] rounded-full border border-black bg-white hover:bg-[#fb4903] flex items-center justify-center transition-colors shrink-0 cursor-pointer"
                              >
                                <Trash2
                                  className="w-4 h-4 text-black"
                                  aria-hidden="true"
                                />
                              </button>
                            )}
                          </div>

                          <div className="space-y-1 min-w-0">
                            <h3
                              className="text-lg font-bold text-black truncate"
                              title={project.name}
                            >
                              {project.name}
                            </h3>
                            <p className="text-xs font-medium text-black/65">
                              Created{" "}
                              {project.created_at
                                ? new Date(
                                    project.created_at
                                  ).toLocaleDateString()
                                : "Unknown"}
                            </p>
                          </div>

                          {isConfirmingDelete ? (
                            <div className="pt-2 border-t border-black/15 space-y-2">
                              <p className="text-xs font-bold text-black">
                                Delete this project permanently?
                              </p>
                              <div className="flex items-center gap-2">
                                <button
                                  type="button"
                                  disabled={isDeletingThis}
                                  onClick={() => handleDeleteProject(project)}
                                  className="flex-1 min-h-[44px] inline-flex items-center justify-center gap-1.5 rounded-full border border-black bg-[#fb4903] px-3 text-xs font-bold text-black hover:opacity-90 disabled:opacity-60 transition-opacity cursor-pointer"
                                >
                                  {isDeletingThis ? (
                                    <Loader2
                                      className="w-3.5 h-3.5 animate-spin shrink-0"
                                      aria-hidden="true"
                                    />
                                  ) : (
                                    <Trash2
                                      className="w-3.5 h-3.5 shrink-0"
                                      aria-hidden="true"
                                    />
                                  )}
                                  <span>Delete</span>
                                </button>
                                <button
                                  type="button"
                                  disabled={isDeletingThis}
                                  onClick={() => setPendingDeleteProjectId(null)}
                                  className="flex-1 min-h-[44px] rounded-full border border-black bg-white px-3 text-xs font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
                                >
                                  Cancel
                                </button>
                              </div>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() =>
                                setSelectedProject(isSelected ? null : project)
                              }
                              aria-pressed={isSelected}
                              className={cn(
                                "w-full min-h-[44px] inline-flex items-center justify-center gap-2 rounded-full border border-black px-4 text-sm font-semibold transition-colors cursor-pointer",
                                isSelected
                                  ? "slush-cta bg-black text-white hover:bg-black/85"
                                  : "slush-ghost bg-white text-black hover:bg-[#e9e9e9]"
                              )}
                            >
                              {isSelected ? (
                                <>
                                  <Check
                                    className="w-4 h-4 shrink-0"
                                    aria-hidden="true"
                                  />
                                  <span>Selected</span>
                                </>
                              ) : (
                                <span>Select Project</span>
                              )}
                            </button>
                          )}
                        </div>
                      );
                    })
                  )}
                </div>
              </TabsContent>

              {/* HISTORY TAB */}
              <TabsContent value="history" className="mt-0">
                {isLoadingHistory ? (
                  <div className="space-y-4" aria-busy="true" aria-label="Loading history">
                    <div className="slush-skeleton h-40 rounded-[24px] bg-[#e9e9e9] border border-black/15" />
                    <div className="slush-skeleton h-40 rounded-[24px] bg-[#e9e9e9] border border-black/15" />
                    <div className="slush-skeleton h-40 rounded-[24px] bg-[#e9e9e9] border border-black/15" />
                  </div>
                ) : history.length === 0 ? (
                  <div className="slush-card-lg bg-[#dceeff] border border-black rounded-[28px] p-10 sm:p-14 text-center space-y-4">
                    <span className="w-14 h-14 mx-auto rounded-full border border-black bg-white flex items-center justify-center">
                      <History
                        className="w-7 h-7 text-black"
                        aria-hidden="true"
                      />
                    </span>
                    <div className="space-y-1.5">
                      <h3 className="text-xl font-bold text-black">
                        No History Yet
                      </h3>
                      <p className="text-sm text-black/75 max-w-sm mx-auto">
                        {selectedProject
                          ? `Optimize a prompt under "${selectedProject.name}" to see it recorded here.`
                          : "Start optimizing prompts to build your history."}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setActiveTab("optimize")}
                      className="slush-cta min-h-[44px] inline-flex items-center gap-2 rounded-full border border-black bg-black px-6 text-sm font-semibold text-white hover:bg-black/85 transition-colors cursor-pointer"
                    >
                      <span>Optimize a Prompt</span>
                      <ArrowRight className="w-4 h-4 shrink-0" aria-hidden="true" />
                    </button>
                  </div>
                ) : (
                  <div className="space-y-4">
                    {history.map((item) => (
                      <article
                        key={item.id}
                        className="slush-card bg-white border border-black rounded-[24px] p-5 sm:p-6 space-y-4"
                      >
                        <div className="flex items-start justify-between gap-3 flex-wrap">
                          <div className="flex items-center gap-3 min-w-0">
                            <div
                              className={cn(
                                "w-12 h-12 rounded-2xl border border-black flex items-center justify-center text-lg font-extrabold text-black tabular-nums shrink-0",
                                getScoreBg(item.score)
                              )}
                              aria-label={`Score ${item.score} out of 100`}
                            >
                              {item.score}
                            </div>
                            <div className="space-y-1 min-w-0">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="slush-badge inline-flex items-center rounded-full border border-black bg-[#dceeff] px-3 py-0.5 text-xs font-bold text-black capitalize whitespace-nowrap">
                                  {item.agent_used}
                                </span>
                                {item.project_name && (
                                  <span className="slush-badge inline-flex items-center gap-1 rounded-full border border-black bg-[#e9ccff] px-3 py-0.5 text-xs font-bold text-black max-w-52 truncate">
                                    <Folder
                                      className="w-3 h-3 shrink-0"
                                      aria-hidden="true"
                                    />
                                    <span className="truncate">
                                      {item.project_name}
                                    </span>
                                  </span>
                                )}
                              </div>
                              <p className="text-xs font-medium text-black/65">
                                {item.created_at
                                  ? new Date(item.created_at).toLocaleString()
                                  : "Unknown"}
                              </p>
                            </div>
                          </div>
                        </div>

                        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                          <div className="rounded-[18px] border border-black/25 bg-[#e9e9e9] p-3.5 space-y-1">
                            <p className="text-xs font-bold uppercase tracking-wider text-black/65">
                              Original
                            </p>
                            <p className="text-xs sm:text-sm text-black/85 leading-relaxed line-clamp-3 break-words">
                              {item.prompt_text}
                            </p>
                          </div>
                          {item.optimized_prompt && (
                            <div className="rounded-[18px] border border-black bg-[#dceeff] p-3.5 space-y-1">
                              <p className="text-xs font-bold uppercase tracking-wider text-black/75">
                                Optimized
                              </p>
                              <p className="text-xs sm:text-sm text-black leading-relaxed line-clamp-3 break-words">
                                {item.optimized_prompt}
                              </p>
                            </div>
                          )}
                        </div>
                      </article>
                    ))}

                    {(history.length >= historyLimit && historyLimit < 50) ||
                    historyLimit > 10 ? (
                      <div className="flex justify-center gap-3 pt-2">
                        {history.length >= historyLimit && historyLimit < 50 && (
                          <button
                            type="button"
                            onClick={() =>
                              setHistoryLimit((prev) =>
                                prev < 25 ? 25 : 50
                              )
                            }
                            className="slush-ghost min-h-[44px] inline-flex items-center justify-center rounded-full border border-black bg-white px-6 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
                          >
                            See more
                          </button>
                        )}
                        {historyLimit > 10 && (
                          <button
                            type="button"
                            onClick={() => setHistoryLimit(10)}
                            className="slush-ghost min-h-[44px] inline-flex items-center justify-center rounded-full border border-black bg-white px-6 text-sm font-semibold text-black hover:bg-[#e9e9e9] transition-colors cursor-pointer"
                          >
                            Show less
                          </button>
                        )}
                      </div>
                    ) : null}
                  </div>
                )}
              </TabsContent>
            </Tabs>
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
