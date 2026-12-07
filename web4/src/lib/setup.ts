import { useQuery } from "@tanstack/react-query";
import { client, ok, type Schemas } from "../api/client";

export type SetupItem = Schemas["SetupItemOut"];

/** What the workspace still has to set up, from the server (one list, used everywhere). */
export const useSetup = () => useQuery({ queryKey: ["setup"], queryFn: () => ok(client.GET("/api/setup")), staleTime: 10_000 });
