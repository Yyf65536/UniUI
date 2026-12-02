import { UIAbility } from '@kit.AbilityKit';
import { window } from '@kit.ArkUI';
export default class EntryAbility extends UIAbility {
  onWindowStageCreate(stage: window.WindowStage): void {
    const w = stage.getMainWindowSync();
    w.setWindowLayoutFullScreen(true).then(() => {
      return w.setWindowSystemBarEnable([]);
    }).then(() => { stage.loadContent('pages/Index'); });
  }
}
