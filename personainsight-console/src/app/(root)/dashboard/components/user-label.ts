export type UserIdentity = {
  name?: string | null;
  w3id?: string | null;
};

export function userLabel(identity?: UserIdentity) {
  return (
    [identity?.name?.trim(), identity?.w3id?.trim()].filter(Boolean).join(" ") ||
    "未命名用户"
  );
}
