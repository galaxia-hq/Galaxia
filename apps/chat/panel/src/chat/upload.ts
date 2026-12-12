import { imageTag, uploadImage } from "@galaxia/ui/message-images";
import { galaxia } from "../core/features";

export { imageTag };

export const upload = (file: File): Promise<string> => uploadImage(file, galaxia.system.agents.upload);
