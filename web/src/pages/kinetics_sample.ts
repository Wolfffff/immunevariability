// Burst kinetics (per sample): app.py "Tab 2" (tab2_scatter) and the sidebar's All/None links.
import { output, withCaption } from '../core/output'
import { plotlyUi } from '../core/plot'
import { kineticsDeps, readSelection, tab2Render, wireFilterLinks } from './kinetics_shared'

export function init(): void {
  wireFilterLinks('tab2')
  output('tab2_scatter', kineticsDeps('tab2'), async () => {
    const { caption, fig } = await tab2Render(readSelection('tab2'))
    return withCaption(caption, plotlyUi(fig, { zoom: true }))
  })
}
