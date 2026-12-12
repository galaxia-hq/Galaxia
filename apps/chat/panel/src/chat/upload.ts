import { imageTag, uploadImage } from "@galaxia/ui/message-images";
import { galaxia } from "../core/features";
import { parse } from "../core/model/keys";

export { imageTag };

export const upload = (file: File, actor: string): Promise<string> =>
  uploadImage(file, (data, options) => galaxia.system.agents.upload(data, { ...options, channel: parse(actor).id }));
