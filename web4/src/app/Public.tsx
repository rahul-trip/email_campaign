// Import useEffect and captureAttribution to record first-touch marketing attribution on public routes.
import { useEffect } from "react";
import { ForgotPassword, PageNotFound, Invitation, RemoveMyData, ResetPassword, SignInLink } from "../pages/public/Account";
import { ChatAppsHelp } from "../pages/public/ChatApps";
import { ConnectApp, OAuthReturn } from "../pages/public/Connect";
import { Landing } from "../pages/public/Landing";
import { RequestInvite } from "../pages/public/RequestInvite";
import { captureAttribution } from "./attribution";
import { GetStartedApp, Home } from "./Home";

/**
 * Every page outside a workspace except sign-in and /admin (main.tsx routes those first): the two
 * landing pages, asking for an invitation, password reset, the emailed sign-in link, remove my data, an invitation, the mailbox and chat-app returns.
 * They are few, so they are picked by path here, and each one leaves with a full page load.
 */
export function PublicApp() {
  const { pathname, search } = window.location;
  // Record first-touch attribution on mount and route change.
  useEffect(() => {
    captureAttribution();
  }, [pathname, search]);
  const params = new URLSearchParams(search);
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (path === "/welcome/job") return <Landing mode="job" />;
  if (path === "/welcome/customer") return <Landing mode="customer" />;
  if (path === "/forgot-password") return <ForgotPassword />;
  if (path === "/reset-password") return <ResetPassword token={params.get("token") ?? ""} />;
  if (path === "/sign-in-link") return <SignInLink token={params.get("token") ?? ""} />;
  if (path === "/remove-my-data") return <RemoveMyData token={params.get("token") ?? ""} />;
  if (path === "/oauth/callback") return <OAuthReturn params={params} />;
  if (path === "/connect") return <ConnectApp request={params.get("request") ?? ""} />;
  if (path === "/help/chat-apps") return <ChatAppsHelp />;
  if (path === "/request-invite") return <RequestInvite />;
  if (path === "/workspaces") return <GetStartedApp page="choose" />;
  if (path === "/workspaces/new") return <GetStartedApp page="new" />;
  if (path === "/workspaces/join") return <GetStartedApp page="join" />;
  const invite = path.match(/^\/invite\/([^/]+)$/);
  if (invite) return <Invitation token={decodeURIComponent(invite[1]!)} />;
  if (path !== "/") return <PageNotFound />;
  return <Home />;
}
