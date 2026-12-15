// CCGS minimal Lyra template. Studio-written, not Epic source — see templates/README.md.

#include "Framework/Application/SlateApplication.h"
#include "Misc/App.h"
#include "Modules/ModuleManager.h"
#include "PreLoadScreenBase.h"
#include "PreLoadScreenManager.h"
#include "Styling/CoreStyle.h"
#include "Widgets/Images/SThrobber.h"
#include "Widgets/Layout/SBorder.h"

/** The screen shown while the engine starts: black with a throbber. Replace the widget to brand it. */
class FCommonPreLoadScreen : public FPreLoadScreenBase
{
public:
	virtual void Init() override
	{
		if (!GIsEditor && FApp::CanEverRender())
		{
			Widget = SNew(SBorder)
				.BorderImage(FCoreStyle::Get().GetBrush("WhiteBrush"))
				.BorderBackgroundColor(FLinearColor::Black)
				.HAlign(HAlign_Center)
				.VAlign(VAlign_Center)
				[
					SNew(SThrobber)
				];
		}
	}

	virtual EPreLoadScreenTypes GetPreLoadScreenType() const override { return EPreLoadScreenTypes::EngineLoadingScreen; }
	virtual TSharedPtr<SWidget> GetWidget() override { return Widget; }
	virtual const TSharedPtr<const SWidget> GetWidget() const override { return Widget; }

private:
	TSharedPtr<SWidget> Widget;
};

class FCommonStartupLoadingScreenModule : public IModuleInterface
{
public:
	virtual void StartupModule() override
	{
		// No screen for servers, the editor, or rendering-less runs.
		if (IsRunningDedicatedServer() || GIsEditor || !FApp::CanEverRender() || !FSlateApplication::IsInitialized())
		{
			return;
		}

		if (FPreLoadScreenManager* Manager = FPreLoadScreenManager::Get())
		{
			PreLoadScreen = MakeShared<FCommonPreLoadScreen>();
			PreLoadScreen->Init();
			Manager->RegisterPreLoadScreen(PreLoadScreen);
			Manager->OnPreLoadScreenManagerCleanUp.AddRaw(this, &FCommonStartupLoadingScreenModule::OnPreLoadScreenManagerCleanUp);
		}
	}

	virtual void ShutdownModule() override
	{
		ReleaseScreen();
	}

	virtual bool IsGameModule() const override { return true; }

private:
	void OnPreLoadScreenManagerCleanUp()
	{
		// The manager is done with startup screens; release ours.
		ReleaseScreen();
	}

	void ReleaseScreen()
	{
		if (PreLoadScreen.IsValid())
		{
			if (FPreLoadScreenManager* Manager = FPreLoadScreenManager::Get())
			{
				Manager->OnPreLoadScreenManagerCleanUp.RemoveAll(this);
				Manager->UnRegisterPreLoadScreen(PreLoadScreen);
			}
			PreLoadScreen->CleanUp();
			PreLoadScreen.Reset();
		}
	}

	TSharedPtr<FCommonPreLoadScreen> PreLoadScreen;
};

IMPLEMENT_MODULE(FCommonStartupLoadingScreenModule, CommonStartupLoadingScreen)
