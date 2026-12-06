import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { PageHeader } from "@/components/common/PageHeader";
import { LoadingState } from "@/components/states/LoadingState";
import { ErrorState } from "@/components/states/ErrorState";
import { adminService } from "@/services/dataServices";
import { normalizeError } from "@/services/apiClient";
import { formatDateTime } from "@/utils/format";

export default function AdminUsersPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["admin", "users"], queryFn: adminService.users });
  const setRole = useMutation({
    mutationFn: ({ id, role }) => adminService.setRole(id, role),
    onSuccess: () => { toast.success("Role updated"); qc.invalidateQueries({ queryKey: ["admin", "users"] }); },
    onError: (e) => toast.error(normalizeError(e).message),
  });
  return (
    <div data-testid="admin-users-page">
      <PageHeader title="Users" description="People who have signed in. Roles are enforced by the server on every request." />
      {q.isLoading && <LoadingState />}
      {q.isError && <ErrorState title="Could not load users" message={normalizeError(q.error).message} onRetry={q.refetch} />}
      {q.data && (
        <div className="overflow-x-auto rounded-lg border bg-white">
          <table className="w-full min-w-[560px] text-sm">
            <thead className="bg-slate-50 text-left text-xs text-muted-foreground"><tr><th className="p-3">Email</th><th className="p-3">Joined</th><th className="p-3">Role</th></tr></thead>
            <tbody>
              {q.data.users.map((u) => (
                <tr key={u.user_id} className="border-t">
                  <td className="break-all p-3">{u.email || u.user_id}</td>
                  <td className="tnum whitespace-nowrap p-3 text-xs">{formatDateTime(u.created_at)}</td>
                  <td className="p-3">
                    <select aria-label={`Role for ${u.email || u.user_id}`} data-testid={`user-role-${u.user_id}`} value={u.role} disabled={setRole.isPending}
                      onChange={(e) => setRole.mutate({ id: u.user_id, role: e.target.value })} className="h-9 rounded-md border bg-white px-2 text-sm">
                      {q.data.roles.map((r) => <option key={r} value={r}>{r}</option>)}
                    </select>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
