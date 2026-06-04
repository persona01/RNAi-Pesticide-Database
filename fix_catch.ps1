$content = Get-Content 'src/components/DetailPage/BaseDetailPage.vue' -Encoding UTF8 -Raw

$nl = "
"
$old = "      } catch (err) {" + $nl + "        console.error(`[BaseDetailPage] Failed to load record ``:, err)" + $nl + "      }" + $nl + "    })"

$new = "      } catch (err) {" + $nl + "        console.error(`[BaseDetailPage] Failed to load record ``:, err)" + $nl + "        loadError.value = `Failed to load record (ID: ``). The record may not exist or the server is unavailable.`" + $nl + "      } finally {" + $nl + "        loading.value = false" + $nl + "      }" + $nl + "    })"

$content = $content.Replace($old, $new)

Set-Content 'src/components/DetailPage/BaseDetailPage.vue' -Value $content -Encoding UTF8 -NoNewline
Write-Output "Done"
