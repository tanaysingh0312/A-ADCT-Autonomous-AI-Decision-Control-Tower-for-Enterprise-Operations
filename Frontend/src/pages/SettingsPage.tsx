import { GlassCard } from "@/components/dashboard/GlassCard";
import { Switch } from "@/components/ui/switch";
import { useDashboardStore } from "@/store/dashboard";
import { Settings as SettingsIcon, Monitor, Zap, Bell, Database } from "lucide-react";

export default function SettingsPage() {
  const { autonomousMode, setAutonomousMode } = useDashboardStore();

  const sections = [
    {
      icon: Zap,
      title: "Autonomous Mode",
      description: "Allow the system to execute decisions without manual approval",
      control: (
        <Switch checked={autonomousMode} onCheckedChange={setAutonomousMode} className="data-[state=checked]:bg-primary" />
      ),
    },
    {
      icon: Monitor,
      title: "Polling Interval",
      description: "Telemetry and anomaly data refresh rate: 2-3 seconds",
      control: <span className="text-xs font-mono text-muted-foreground">2s / 3s</span>,
    },
    {
      icon: Bell,
      title: "Alert Notifications",
      description: "Receive alerts for critical anomalies and failed executions",
      control: <Switch defaultChecked className="data-[state=checked]:bg-primary" />,
    },
    {
      icon: Database,
      title: "API Endpoints",
      description: "Backend services running on localhost:8001–8009",
      control: <span className="text-xs font-mono text-success">CONFIGURED</span>,
    },
  ];

  return (
    <div className="max-w-[800px] mx-auto space-y-5">
      <div className="flex items-center gap-2">
        <SettingsIcon className="h-5 w-5 text-muted-foreground" />
        <h1 className="text-xl font-bold text-foreground">Settings</h1>
      </div>

      <div className="space-y-3 animate-fade-in">
        {sections.map((s) => (
          <GlassCard key={s.title} className="p-5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="p-2 rounded-lg bg-muted/50 border border-border">
                  <s.icon className="h-4 w-4 text-muted-foreground" />
                </div>
                <div>
                  <h3 className="text-sm font-medium text-foreground">{s.title}</h3>
                  <p className="text-[11px] text-muted-foreground">{s.description}</p>
                </div>
              </div>
              {s.control}
            </div>
          </GlassCard>
        ))}
      </div>
    </div>
  );
}
