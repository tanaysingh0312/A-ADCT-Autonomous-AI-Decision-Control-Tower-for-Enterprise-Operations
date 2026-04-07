export function LoadingState({ label }: { label?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 py-8">
      <div className="relative">
        <div className="h-8 w-8 rounded-full border-2 border-muted" />
        <div className="absolute inset-0 h-8 w-8 rounded-full border-2 border-transparent border-t-primary animate-spin" />
      </div>
      <p className="text-[11px] font-mono text-muted-foreground">{label || "Loading..."}</p>
    </div>
  );
}
