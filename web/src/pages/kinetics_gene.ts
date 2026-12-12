// Burst kinetics (per gene): app.py "Tab 1" (tab1_scatter) and the sidebar's All/None links.
import { output, withCaption } from '../core/output'
import { plotlyUi } from '../core/plot'
import { kineticsDeps, readSelection, tab1Render, wireFilterLinks } from './kinetics_shared'

export function init(): void {
  wireFilterLinks('tab1')
  output('tab1_scatter', kineticsDeps('tab1'), async () => {
    const { caption, fig } = await tab1Render(readSelection('tab1'))
    return withCaption(caption, plotlyUi(fig, { zoom: true }))
  })
}
