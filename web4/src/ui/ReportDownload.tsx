import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { client } from "../api/client";
import { Button } from "./core";

type Answer = { data?: unknown; error?: unknown; response: Response };

/** The file name the server chose (Content-Disposition), or a plain fallback. */
function fileName(response: Response) {
  const named = /filename="([^"]+)"/.exec(response.headers.get("Content-Disposition") ?? "");
  return named?.[1] ?? "job-search-report.pdf";
}

/** Ask for the PDF, save it, or throw a sentence for the person. */
async function save(request: Promise<Answer>) {
  let answer: Answer;
  try {
    answer = await request;
  } catch {
    throw new Error("The report could not be downloaded. Check your connection and try again.");
  }
  if (!answer.response.ok || !(answer.data instanceof Blob)) {
    const problem = answer.error as { detail?: string } | string | undefined;
    const detail = typeof problem === "object" ? problem?.detail : undefined;
    throw new Error(detail ?? "The report could not be made just now. Try again in a minute.");
  }
  const link = document.createElement("a");
  link.href = URL.createObjectURL(answer.data);
  link.download = fileName(answer.response);
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Download a job seeker's search report: the person's own, or (staff) one workspace's. */
export function ReportDownload({ workspaceId, label = "Download report (PDF)", busyLabel = "Making your report…" }: { workspaceId?: string; label?: string; busyLabel?: string }) {
  const download = useMutation({
    mutationFn: () =>
      save(
        workspaceId
          ? client.GET("/api/admin/workspaces/{workspace_id}/report/job-search.pdf", { params: { path: { workspace_id: workspaceId } }, parseAs: "blob" })
          : client.GET("/api/report/job-search.pdf", { parseAs: "blob" }),
      ),
  });
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Button variant={workspaceId ? "secondary" : "primary"} size={workspaceId ? "sm" : undefined} busy={download.isPending} onClick={() => download.mutate()}>
        <Download className="size-4" aria-hidden /> {download.isPending ? busyLabel : label}
      </Button>
      {download.isError && (
        <p role="alert" className="text-small text-error">
          {download.error.message}
        </p>
      )}
    </div>
  );
}
