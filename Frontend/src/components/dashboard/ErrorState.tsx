import { AlertTriangle } from "lucide-react";

export function ErrorState({ message }: { message?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 py-8">
      <div className="p-3 rounded-full bg-destructive/10">
        <AlertTriangle className="h-6 w-6 text-destructive" />
      </div>
      <p className="text-sm font-mono text-destructive">{message || "Service unavailable"}</p>
      <p className="text-[10px] text-muted-foreground">Check if the backend service is running</p>
    </div>
  );
}
