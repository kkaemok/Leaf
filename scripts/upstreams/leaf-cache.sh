#!/usr/bin/env bash
# Optional recovery for unavailable Leaf POMs. Use a dedicated GRADLE_USER_HOME.
set -euo pipefail
: "${GRADLE_USER_HOME:?Set GRADLE_USER_HOME to a new absolute directory}"
[[ "$GRADLE_USER_HOME" == /* && ! -e "$GRADLE_USER_HOME" ]] || {
    echo 'Choose a new absolute GRADLE_USER_HOME' >&2
    exit 1
}
mkdir -p "$GRADLE_USER_HOME"
repo="$GRADLE_USER_HOME/leaf-cache"
fetch() {
    local path=$1 checksum=$2
    mkdir -p "$repo/$(dirname "$path")"
    curl --fail --location --retry 2 --silent --show-error "https://maven.leafmc.one/snapshots/$path" -o "$repo/$path"
    echo "$checksum  $repo/$path" | sha256sum --check -
}
# SHA-256 values from META-INF/libraries.list in Winds-Studio/Leaf build 26.3-52.
fetch com/github/thatsmusic99/ConfigurationMaster-API/v2.0.0-rc.3/ConfigurationMaster-API-v2.0.0-rc.3.jar \
    fde82128886e4bc9066857c27fbdabd0c06d3bad4077ad8905f0f4144e859230
fetch me/lucko/spark-api/0.1-dev-284ead8-SNAPSHOT/spark-api-0.1-dev-284ead8-20260826.125727-1.jar \
    287aacd373d00a76016f8add0aa493843b29ccd778cce48663fe091c977cde45
fetch me/lucko/spark-paper/1.10-dev-284ead8-SNAPSHOT/spark-paper-1.10-dev-284ead8-20260826.125812-1.jar \
    b1e90169887046ea94676ea33e4ab8146139f5779d0579853e47f51809b2e1aa
cat > "$GRADLE_USER_HOME/init.gradle" <<'GRADLE'
beforeSettings { settings ->
    settings.pluginManagement.repositories.gradlePluginPortal()
    settings.pluginManagement.repositories.maven {
        url = new File(gradle.gradleUserHomeDir, "leaf-cache").toURI()
        content { includeGroupByRegex("cn[.]dreeam.*") }
    }
}
allprojects {
    repositories {
        exclusiveContent {
            forRepository {
                maven {
                    url = new File(gradle.gradleUserHomeDir, "leaf-cache").toURI()
                    metadataSources { mavenPom(); artifact() }
                }
            }
            filter {
                includeModule("com.github.thatsmusic99", "ConfigurationMaster-API")
                includeModule("cn.dreeam", "quantumleaper")
                includeModule("me.lucko", "spark-api")
                includeModule("me.lucko", "spark-paper")
            }
        }
    }
}
GRADLE
leaper="$GRADLE_USER_HOME/QuantumLeaper"
git clone --no-checkout https://github.com/Winds-Studio/QuantumLeaper.git "$leaper"
git -C "$leaper" switch --detach 533fd54cefc58620b29b9db3c73088031fdf87a9
./gradlew --project-dir "$leaper" -Dmaven.repo.local="$repo" \
    :gradle-plugin:publishToMavenLocal :publishToMavenLocal
