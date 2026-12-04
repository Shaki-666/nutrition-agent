<script setup lang="ts">
import { onLaunch } from '@dcloudio/uni-app'
import { useSessionStore } from './stores/session'

onLaunch(() => { const session=useSessionStore();session.restore();void session.recover() })
</script>

<style lang="scss">
@import './styles.scss';
</style>
