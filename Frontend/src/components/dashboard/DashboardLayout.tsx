import { ReactNode } from "react";
import { cn } from "@/lib/utils";
import {
  Activity,
  BarChart3,
  AlertTriangle,
  Bot,
  Brain,
  Shield,
  FileText,
  LayoutDashboard,
  Settings,
  Menu,
} from "lucide-react";
import { NavLink } from "@/components/NavLink";
import { TopBar } from "@/components/dashboard/TopBar";
import { useTelemetry } from "@/hooks/use-api";
import {
  Sidebar,
  SidebarContent,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarTrigger,
  useSidebar,
} from "@/components/ui/sidebar";

const navItems = [
  { title: "Overview", url: "/", icon: LayoutDashboard },
  { title: "Telemetry", url: "/telemetry", icon: Activity },
  { title: "Anomalies", url: "/anomalies", icon: AlertTriangle },
  { title: "Agents", url: "/agents", icon: Bot },
  { title: "Decisions", url: "/decisions", icon: Brain },
  { title: "Execution", url: "/execution", icon: Shield },
  { title: "Audit Logs", url: "/audit", icon: FileText },
];

function AppSidebar() {
  const { state } = useSidebar();
  const collapsed = state === "collapsed";

  return (
    <Sidebar collapsible="icon" className="border-r border-slate-200">
      <SidebarContent className="bg-white">
        <div className="p-6">
          {!collapsed ? (
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-xl bg-blue-600 flex items-center justify-center shadow-lg shadow-blue-500/20">
                <BarChart3 className="h-4 w-4 text-white" />
              </div>
              <div className="flex flex-col">
                <span className="font-black text-sm text-slate-900 tracking-tight leading-none uppercase">A-ADCT</span>
                <span className="text-[9px] font-bold text-slate-400 uppercase tracking-widest mt-1">Control Tower</span>
              </div>
            </div>
          ) : (
            <div className="flex justify-center">
              <div className="w-8 h-8 rounded-xl bg-blue-600 flex items-center justify-center shadow-lg shadow-blue-500/20">
                <BarChart3 className="h-4 w-4 text-white" />
              </div>
            </div>
          )}
        </div>

        <SidebarGroup className="px-3">
          <SidebarGroupLabel className="px-3 py-2 text-[10px] font-black uppercase tracking-[0.2em] text-slate-400">
            Operations
          </SidebarGroupLabel>
          <SidebarGroupContent>
            <SidebarMenu>
              {navItems.map((item) => (
                <SidebarMenuItem key={item.title}>
                  <SidebarMenuButton asChild className="h-11 px-3">
                    <NavLink
                      to={item.url}
                      end={item.url === "/"}
                      className="flex items-center w-full px-3 transition-all duration-200 rounded-xl group"
                      activeClassName="bg-blue-50 text-blue-600 font-bold border border-blue-100/50"
                    >
                      <item.icon className={cn(
                        "h-4 w-4 mr-3 transition-colors",
                        "group-hover:text-blue-600"
                      )} />
                      {!collapsed && (
                        <span className="text-[13px] tracking-tight">{item.title}</span>
                      )}
                    </NavLink>
                  </SidebarMenuButton>
                </SidebarMenuItem>
              ))}
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>

        <SidebarGroup className="mt-auto px-3 pb-6">
          <SidebarGroupContent>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton asChild className="h-11 px-3">
                  <NavLink
                    to="/settings"
                    className="flex items-center w-full px-3 transition-all duration-200 rounded-xl group"
                    activeClassName="bg-blue-50 text-blue-600 font-bold border border-blue-100/50"
                  >
                    <Settings className="h-4 w-4 mr-3 group-hover:text-blue-600" />
                    {!collapsed && <span className="text-[13px] tracking-tight">Settings</span>}
                  </NavLink>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarGroupContent>
        </SidebarGroup>
      </SidebarContent>
    </Sidebar>
  );
}

function DashboardHeader() {
  const telemetry = useTelemetry();
  const isOnline = !telemetry.isError;

  return (
    <header className="h-16 flex items-center border-b border-slate-200 px-6 bg-white/80 backdrop-blur-xl shrink-0 sticky top-0 z-20">
      <SidebarTrigger className="mr-6 text-slate-400 hover:text-slate-900 transition-colors" />
      <div className="flex-1">
        <TopBar systemOnline={isOnline} />
      </div>
    </header>
  );
}

export function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <SidebarProvider>
      <div className="min-h-screen flex w-full bg-[#f9fafb]">
        <AppSidebar />
        <div className="flex-1 flex flex-col min-w-0">
          <DashboardHeader />
          <main className="flex-1 overflow-auto p-8 grid-pattern">
            {children}
          </main>
        </div>
      </div>
    </SidebarProvider>
  );
}
