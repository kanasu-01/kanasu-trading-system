import { useSearchParams } from "react-router-dom";
import { WalkForwardScreen } from "@/walkforward/WalkForwardScreen";
import { studyWalkForward } from "./studyWalkForward";
import { WfaPage } from "./WfaPage";

export function WalkForwardRoute() {
  const [query] = useSearchParams();
  return studyWalkForward(query) ? <WfaPage /> : <WalkForwardScreen />;
}
