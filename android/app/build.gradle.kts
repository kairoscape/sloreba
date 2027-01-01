import java.util.Properties

plugins {
    alias(libs.plugins.android.application)
    alias(libs.plugins.kotlin.compose)
}

val shared = rootProject.layout.projectDirectory.dir("../assets")          // the computer's themes and font

// store.sh builds for the Play Store, with a key that is kept outside this repository. Everything else is for trying out.
val store = providers.gradleProperty("store").isPresent
val key = Properties().apply {
    if (store) load(providers.fileContents(rootProject.layout.projectDirectory.file("keystore.properties")).asText.get().reader())
}

android {
    namespace = "com.kairoscape.sloreba"
    compileSdk { version = release(37) }
    ndkVersion = "30.0.16248370"

    defaultConfig {
        applicationId = "com.kairoscape.sloreba"
        minSdk = 26
        targetSdk = 37
        versionCode = 3
        versionName = "1.2.0"
        testInstrumentationRunner = "androidx.test.runner.AndroidJUnitRunner"
        ndk { abiFilters += listOf("arm64-v8a", "armeabi-v7a", "x86_64") }  // the last one: Chromebooks, emulators
        externalNativeBuild { cmake { arguments += "-DANDROID_STL=c++_static" } }
    }

    externalNativeBuild {
        cmake {
            path = file("src/main/cpp/CMakeLists.txt")
            version = "3.31.6"
        }
    }

    signingConfigs {
        if (store) create("store") {
            storeFile = file(key.getProperty("storeFile"))
            storePassword = key.getProperty("storePassword")
            keyAlias = key.getProperty("keyAlias")
            keyPassword = key.getProperty("storePassword")
        }
    }

    buildTypes {
        debug {
            applicationIdSuffix = ".debug"
        }
        release {
            optimization { enable = true }
            isShrinkResources = true
            signingConfig = signingConfigs.getByName(if (store) "store" else "debug")
            ndk { debugSymbolLevel = "SYMBOL_TABLE" }                       // crash reports in the Play Console name the C++ functions
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    buildFeatures { compose = true }
    androidResources { localeFilters += "en" }
    packaging { resources { excludes += setOf("META-INF/*.kotlin_module", "META-INF/*.version", "kotlin/**", "DebugProbesKt.bin") } }
}

// The themes and the font are the very same files as on the computer.
abstract class ShareAssets : Sync() {
    @get:OutputDirectory
    abstract val into: DirectoryProperty
}

androidComponents {
    onVariants { variant ->
        val share = tasks.register<ShareAssets>("share${variant.name.replaceFirstChar(Char::uppercase)}Assets") {
            from(shared.dir("themes")) { into("themes") }
            from(shared.dir("fonts")) { into("fonts"); include("*.ttf"); exclude("Cabin-Regular.ttf") }
            from(shared.dir("fonts")) { into("licences"); include("OFL.txt") }
            from(shared.file("../LICENSE")) { into("licences"); rename { "GPL-3.0.txt" } }
            from(shared.file("../licenses/Apache-2.0.txt")) { into("licences") }
            into.set(layout.buildDirectory.dir("shared/${variant.name}"))
            into(into)
        }
        variant.sources.assets?.addGeneratedSourceDirectory(share, ShareAssets::into)
    }
}

// Rubber Band's source is not in this repository: it is downloaded once, and checked.
val rubberBand = rootProject.layout.projectDirectory.dir("rubberband")
val fetchRubberBand = tasks.register<Exec>("fetchRubberBand") {
    val python = if (System.getProperty("os.name").startsWith("Windows")) "python" else "python3"
    commandLine(python, rootProject.file("tools/fetch_rubberband.py").path)
    outputs.dir(rubberBand)
    val there = rubberBand.file("COPYING").asFile
    onlyIf { !there.exists() }
}
tasks.matching { it.name.startsWith("configureCMake") || it.name.startsWith("preBuild") }.configureEach { dependsOn(fetchRubberBand) }

dependencies {
    implementation(platform(libs.compose.bom))
    implementation(libs.compose.foundation)
    implementation(libs.compose.ui)
    implementation(libs.core)
    implementation(libs.activity.compose)
    implementation(libs.lifecycle.compose)
    implementation(libs.lifecycle.viewmodel)
    implementation(libs.media3.exoplayer)
    implementation(libs.media3.session)
    testImplementation(libs.junit)
    testImplementation(libs.json)
    androidTestImplementation(libs.test.runner)
    androidTestImplementation(libs.test.junit)
}
